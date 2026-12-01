"""Postgres integration checks: JSONB state round-trip, DB-level ON DELETE CASCADE, isolation.

Skipped unless TEST_DATABASE_URL points at a Postgres database, e.g.
TEST_DATABASE_URL=postgresql://postgres@localhost:55432/brandtest pytest tests/test_postgres.py

These tests DROP and recreate the tables. They refuse to run on a database whose `brands` table
already holds rows, so they can never wipe real data: use an empty database or a Neon test branch.
"""

import json
import os

import pytest
from sqlalchemy import delete, func, inspect, select
from sqlalchemy.orm import sessionmaker

from app.config import normalise_db_url
from app.db import build_engine
from app.models import Base, Brand, Message
from app.schemas import BrandCreate
from app.services import brand_service, chat_service
from tests.conftest import FakeLLM, turn_json

URL = os.getenv("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(
    not URL.startswith(("postgres://", "postgresql")), reason="no Postgres URL"
)


@pytest.fixture
def session():
    engine = build_engine(URL)
    if inspect(engine).has_table("brands"):
        with engine.connect() as conn:
            if conn.scalar(select(func.count()).select_from(Brand)):
                engine.dispose()
                pytest.skip(
                    "brands table has data; refusing to drop it (use an empty test database)"
                )
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Base.metadata.create_all(engine)  # idempotent
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_url_normalised():
    assert normalise_db_url("postgres://u:p@h/db").startswith("postgresql+psycopg://")
    assert normalise_db_url("postgresql://u:p@h/db?sslmode=require").startswith(
        "postgresql+psycopg://"
    )


def test_schema_types_and_cascade_on_postgres(session):
    insp = inspect(session.get_bind())
    state_col = next(c for c in insp.get_columns("brands") if c["name"] == "state")
    assert state_col["type"].__class__.__name__ == "JSONB"
    fk = insp.get_foreign_keys("messages")[0]
    assert fk["options"].get("ondelete") == "CASCADE"


def test_chat_isolation_and_db_cascade_on_postgres(session):
    llm = FakeLLM()
    llm.responder = lambda m: turn_json(
        "ok",
        tagline="Toy tagline" if "Toys" in json.dumps(m) else "Fit tagline",
        constraints=["kids toys"] if "Toys" in json.dumps(m) else ["fitness", "premium"],
    )
    a = brand_service.create_brand(session, BrandCreate(name="Fitness Brand"))
    b = brand_service.create_brand(session, BrandCreate(name="Kids Toys Brand"))
    chat_service.handle_chat(session, llm, a.id, "I want a fitness brand", 12)
    chat_service.handle_chat(session, llm, b.id, "Wooden toys", 12)

    session.expire_all()
    assert session.get(Brand, a.id).state["constraints"] == [
        "fitness",
        "premium",
    ]  # JSONB round-trip
    assert "premium" not in json.dumps(llm.calls[-1]).lower()

    # Delete at the database level (not through the ORM) to prove the FK cascade itself.
    session.execute(delete(Brand).where(Brand.id == a.id))
    session.commit()
    n_a = session.scalar(select(func.count(Message.id)).where(Message.brand_id == a.id))
    n_b = session.scalar(select(func.count(Message.id)).where(Message.brand_id == b.id))
    assert (n_a, n_b) == (0, 2)
