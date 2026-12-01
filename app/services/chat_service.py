"""One chat turn for one brand: load its context, call the LLM, merge state, save atomically."""

import json
import logging
import re
from dataclasses import dataclass

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.errors import LLMInvalidOutput
from app.llm.client import LLMClient
from app.llm.prompts import REFINE_RETRY_INSTRUCTION
from app.models import Message, utcnow
from app.schemas import BrandState, LLMTurn, StateUpdate
from app.services import brand_service, summarizer
from app.services.context_builder import (
    BrandContext,
    ChatMessage,
    Turn,
    build_chat_messages,
    build_repair_messages,
)

log = logging.getLogger(__name__)

CHAT_TEMPERATURE = 0.7

# Cheap heuristic (no extra LLM call): does the user ask to change the current direction?
REFINEMENT_RE = re.compile(
    r"\b(more|less|make (it|them|this)|change|another|different|instead|alternative|other|"
    r"rework|redo|revise|tweak|rename|swap|target|focus on|aim (at|for)|try again)\b",
    re.IGNORECASE,
)
OPTIONS_RE = re.compile(
    r"\b(options?|alternatives?|(more|another|other|extra) (names?|taglines?))\b", re.IGNORECASE
)

FALLBACK_REPLY = (
    "I had trouble formatting my answer, so the brand sheet was not updated. "
    "Please repeat or rephrase your last request."
)


@dataclass(frozen=True)
class ChatResult:
    reply: str
    brand_id: str
    state: BrandState


def merge_state(current: BrandState, update: StateUpdate) -> BrandState:
    """Apply the non-null fields of `update`; bump the version only if something changed."""
    changes = {k: v for k, v in update.model_dump(exclude_none=True).items()}
    merged = current.model_copy(update=changes)
    if merged.model_dump(exclude={"version"}) != current.model_dump(exclude={"version"}):
        merged.version = current.version + 1
    return merged


def _parse(raw: str) -> LLMTurn:
    return LLMTurn.model_validate(json.loads(raw))


def _fallback_reply(raw: str) -> str:
    """Best-effort reply text from an invalid output."""
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("reply"), str) and data["reply"].strip():
            return data["reply"].strip()
    except json.JSONDecodeError:
        if raw.strip() and not raw.lstrip().startswith("{"):
            return raw.strip()
    return FALLBACK_REPLY


def is_refinement(message: str) -> bool:
    """True when the message asks to change something ("more X", "make it Y", "another ...")."""
    return bool(REFINEMENT_RE.search(message))


def is_options_request(message: str) -> bool:
    """True when the message only asks for more choices ("one more name option", "another tagline")."""
    return bool(OPTIONS_RE.search(message))


def unchanged_core(before: BrandState, after: BrandState, options_request: bool = False) -> bool:
    """True when a refinement left the brand visibly unchanged.

    Normally that means the same recommended name and tagline. For an options request, new name or
    tagline options are the expected change: forcing a new recommended name there made the model fall
    back to older names, so new options alone count as a change.
    """
    same_core = before.selected_name == after.selected_name and before.tagline == after.tagline
    if not options_request:
        return same_core
    same_options = (
        before.name_suggestions == after.name_suggestions
        and before.alternate_taglines == after.alternate_taglines
    )
    return same_core and same_options


def generate_turn(llm: LLMClient, messages: list[ChatMessage]) -> tuple[str, StateUpdate | None]:
    """Call the LLM; on invalid output retry once with a repair instruction, then fall back.

    Returns (reply, state_update). state_update is None when the fallback was used.
    """
    raw = ""
    error = ""
    for attempt in range(2):
        prompt = messages if attempt == 0 else build_repair_messages(messages, raw, error)
        try:
            raw = llm.complete_json(prompt, temperature=CHAT_TEMPERATURE)
            turn = _parse(raw)
            return turn.reply.strip(), turn.state_update
        except LLMInvalidOutput as exc:
            raw, error = exc.raw, "invalid JSON"
        except json.JSONDecodeError as exc:
            error = f"invalid JSON: {exc.msg}"
        except ValidationError as exc:
            error = f"schema error: {exc.errors()[0]['msg']}"
        log.warning("LLM output invalid (attempt %d): %s", attempt + 1, error)
    return _fallback_reply(raw), None


def handle_chat(
    db: Session, llm: LLMClient, brand_id: str, message: str, max_recent: int
) -> ChatResult:
    """Run one turn for `brand_id` using only that brand's state, summary and recent messages.

    Messages and state are written in one transaction. If the LLM call fails, nothing is saved and
    the LLM error propagates (rendered as 502/503).
    """
    brand = brand_service.get_brand(db, brand_id)
    try:
        summarizer.maybe_summarize(db, llm, brand, max_recent)
        recent = brand_service.recent_messages(db, brand.id, max_recent, brand.summarized_upto_id)
        current = BrandState.model_validate(brand.state or {})
        ctx = BrandContext(
            name=brand.name,
            description=brand.description,
            state=current,
            summary=brand.summary,
            recent=[Turn(m.role, m.content) for m in recent],
        )
        prompt = build_chat_messages(ctx, message)
        reply, update = generate_turn(llm, prompt)
        new_state = merge_state(current, update) if update is not None else current

        # Refinement guarantee: a change request must visibly change the name or the tagline.
        # One corrective retry at most; keep the first answer if the retry is not usable.
        if (
            update is not None
            and current.version > 0
            and is_refinement(message)
            and unchanged_core(current, new_state, is_options_request(message))
        ):
            log.info("Refinement returned the same name and tagline; retrying once")
            retry_prompt = [
                *prompt,
                {"role": "assistant", "content": reply},
                {"role": "user", "content": REFINE_RETRY_INSTRUCTION},
            ]
            retry_reply, retry_update = generate_turn(llm, retry_prompt)
            if retry_update is not None:
                reply, new_state = retry_reply, merge_state(current, retry_update)

        db.add(Message(brand_id=brand.id, role="user", content=message))
        db.add(Message(brand_id=brand.id, role="assistant", content=reply))
        brand.state = new_state.model_dump()
        brand.updated_at = utcnow()
        db.commit()
    except Exception:
        db.rollback()
        raise
    return ChatResult(reply=reply, brand_id=brand.id, state=new_state)
