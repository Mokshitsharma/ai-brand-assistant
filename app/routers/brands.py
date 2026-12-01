"""Brand endpoints. Thin: validate, call the service, shape the response."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas import BrandContextOut, BrandCreate, BrandListItem, BrandOut, ErrorResponse
from app.services import brand_service

router = APIRouter(prefix="/brands", tags=["brands"])
NOT_FOUND = {404: {"model": ErrorResponse}}


@router.post("", response_model=BrandOut, status_code=status.HTTP_201_CREATED)
def create_brand(data: BrandCreate, db: Session = Depends(get_db)) -> BrandOut:
    """Create a brand with its own empty context."""
    brand = brand_service.create_brand(db, data)
    return brand_service.to_brand_out(db, brand)


@router.get("", response_model=list[BrandListItem])
def list_brands(db: Session = Depends(get_db)) -> list[BrandListItem]:
    """List brands, most recently active first."""
    return brand_service.list_brands(db)


@router.get("/{brand_id}", response_model=BrandOut, responses=NOT_FOUND)
def get_brand(brand_id: UUID, db: Session = Depends(get_db)) -> BrandOut:
    """Brand detail."""
    return brand_service.to_brand_out(db, brand_service.get_brand(db, str(brand_id)))


@router.get("/{brand_id}/context", response_model=BrandContextOut, responses=NOT_FOUND)
def get_brand_context(
    brand_id: UUID,
    limit: int | None = Query(default=None, ge=1, le=200, description="Recent messages to return"),
    db: Session = Depends(get_db),
) -> BrandContextOut:
    """Structured state, rolling summary and recent messages of one brand."""
    return brand_service.get_context(db, str(brand_id), limit or get_settings().max_recent_messages)


@router.delete("/{brand_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
def delete_brand(brand_id: UUID, db: Session = Depends(get_db)) -> Response:
    """Delete a brand and all its messages."""
    brand_service.delete_brand(db, str(brand_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
