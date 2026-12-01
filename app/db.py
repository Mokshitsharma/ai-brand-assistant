"""Engine and session handling. One engine per process (one per serverless instance)."""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from app.config import get_settings, normalise_db_url
from app.models import Base


def build_engine(url: str) -> Engine:
    """Create an engine suited to the backend.

    SQLite: enable foreign keys (needed for ON DELETE CASCADE); in-memory DBs share one connection.
    Postgres: NullPool, because Neon's PgBouncer pools connections and serverless instances are short-lived.
    """
    url = normalise_db_url(url)
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _record) -> None:  # noqa: ANN001
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return engine
    # NullPool: every checkout opens a fresh connection, so pool_pre_ping is not needed.
    # prepare_threshold=None: no server-side prepared statements, which PgBouncer (Neon's pooler)
    # in transaction mode cannot always route back to the same connection.
    return create_engine(url, poolclass=NullPool, connect_args={"prepare_threshold": None})


engine = build_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
_schema_ready = False


def init_db() -> None:
    """Create tables if missing. Idempotent, so it is safe on every cold start."""
    global _schema_ready
    if not _schema_ready:
        Base.metadata.create_all(engine)
        _schema_ready = True


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    init_db()
    with SessionLocal() as session:
        yield session
