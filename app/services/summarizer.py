"""Rolling summary: folds older messages of one brand into `brand.summary`."""

import json
import logging

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import LLMError
from app.llm.client import LLMClient
from app.models import Brand, Message
from app.schemas import SummaryOutput
from app.services.context_builder import Turn, build_summary_messages

log = logging.getLogger(__name__)


def maybe_summarize(db: Session, llm: LLMClient, brand: Brand, max_recent: int) -> bool:
    """If this brand has more than `max_recent` unsummarised messages, summarise the oldest ones.

    Keeps the newest `max_recent // 2` raw, so the extra LLM call runs every few turns rather than on
    every turn. Changes are added to the session but NOT committed: the caller commits them together
    with the chat turn. A failed summary is logged and skipped; the chat still works on raw messages.
    Returns True when the summary was updated.
    """
    pending = (
        db.scalar(
            select(func.count(Message.id)).where(
                Message.brand_id == brand.id, Message.id > brand.summarized_upto_id
            )
        )
        or 0
    )
    if pending <= max_recent:
        return False

    to_fold = db.scalars(
        select(Message)
        .where(Message.brand_id == brand.id, Message.id > brand.summarized_upto_id)
        .order_by(Message.id)
        .limit(pending - max(max_recent // 2, 1))
    ).all()
    turns = [Turn(m.role, m.content) for m in to_fold]
    try:
        raw = llm.complete_json(
            build_summary_messages(brand.summary, turns), temperature=0.2, max_tokens=400
        )
        summary = SummaryOutput.model_validate(json.loads(raw)).summary
    except (LLMError, ValidationError, json.JSONDecodeError) as exc:
        log.warning("Summary skipped for brand %s: %s", brand.id, exc)
        return False

    brand.summary = summary.strip()
    brand.summarized_upto_id = to_fold[-1].id
    return True
