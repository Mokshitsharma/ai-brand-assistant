"""Brand CRUD and per-brand message queries. Every query is scoped to a single brand_id."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import BrandNotFound
from app.models import Brand, Message
from app.schemas import (
    BrandContextOut,
    BrandCreate,
    BrandListItem,
    BrandOut,
    BrandState,
    MessageOut,
)


def create_brand(db: Session, data: BrandCreate) -> Brand:
    """Create a brand with an empty state (version 0)."""
    brand = Brand(name=data.name, description=data.description, state=BrandState().model_dump())
    db.add(brand)
    db.commit()
    return brand


def get_brand(db: Session, brand_id: str) -> Brand:
    """Load one brand or raise BrandNotFound."""
    brand = db.get(Brand, brand_id)
    if brand is None:
        raise BrandNotFound(brand_id)
    return brand


def count_messages(db: Session, brand_id: str) -> int:
    """Number of messages stored for one brand."""
    return db.scalar(select(func.count(Message.id)).where(Message.brand_id == brand_id)) or 0


def recent_messages(db: Session, brand_id: str, limit: int, after_id: int = 0) -> list[Message]:
    """The newest `limit` messages of one brand with id > after_id, oldest first."""
    rows = db.scalars(
        select(Message)
        .where(Message.brand_id == brand_id, Message.id > after_id)
        .order_by(Message.id.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def list_brands(db: Session) -> list[BrandListItem]:
    """All brands with message counts, most recently active first."""
    counts = (
        select(Message.brand_id, func.count(Message.id).label("n"))
        .group_by(Message.brand_id)
        .subquery()
    )
    rows = db.execute(
        select(Brand, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.brand_id == Brand.id)
        .order_by(Brand.updated_at.desc())
    ).all()
    return [
        BrandListItem(
            id=b.id,
            name=b.name,
            selected_name=(b.state or {}).get("selected_name"),
            updated_at=b.updated_at,
            message_count=n,
        )
        for b, n in rows
    ]


def to_brand_out(db: Session, brand: Brand) -> BrandOut:
    """Serialise a brand with its message count."""
    return BrandOut(
        id=brand.id,
        name=brand.name,
        description=brand.description,
        state=BrandState.model_validate(brand.state or {}),
        message_count=count_messages(db, brand.id),
        created_at=brand.created_at,
        updated_at=brand.updated_at,
    )


def get_context(db: Session, brand_id: str, limit: int) -> BrandContextOut:
    """Structured state, rolling summary and the latest `limit` messages of one brand."""
    brand = get_brand(db, brand_id)
    return BrandContextOut(
        brand_id=brand.id,
        name=brand.name,
        description=brand.description,
        state=BrandState.model_validate(brand.state or {}),
        summary=brand.summary,
        message_count=count_messages(db, brand.id),
        recent_messages=[
            MessageOut.model_validate(m) for m in recent_messages(db, brand.id, limit)
        ],
    )


def delete_brand(db: Session, brand_id: str) -> None:
    """Delete a brand; its messages go with it (ON DELETE CASCADE)."""
    brand = get_brand(db, brand_id)
    db.delete(brand)
    db.commit()
