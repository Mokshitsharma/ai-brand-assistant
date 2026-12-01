"""Pydantic models for the API and for the LLM output contract."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import get_settings

LIST_FIELDS = ("name_suggestions", "alternate_taglines", "keywords", "constraints")
TEXT_FIELDS = ("selected_name", "tagline", "target_audience", "tone", "positioning")


def _to_text(value: Any) -> Any:
    """Flatten objects/lists the model sometimes returns for text fields."""
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_to_text(v)}" for k, v in value.items())
    if isinstance(value, list):
        return ", ".join(str(_to_text(v)) for v in value)
    return value


def _to_list(value: Any) -> Any:
    """Accept a single string where a list is expected; drop empty items."""
    if value is None:
        return value
    if isinstance(value, str):
        value = [value]
    if isinstance(value, list):
        return [str(_to_text(v)).strip() for v in value if str(_to_text(v)).strip()][:8]
    return value


# ---------- brand state ----------


class BrandState(BaseModel):
    """The structured, always-current recommendation for one brand."""

    name_suggestions: list[str] = Field(default_factory=list)
    selected_name: str | None = None
    tagline: str | None = None
    alternate_taglines: list[str] = Field(default_factory=list)
    target_audience: str | None = None
    tone: str | None = None
    positioning: str | None = None
    keywords: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    version: int = 0


class StateUpdate(BaseModel):
    """Partial state returned by the LLM. Only fields present (and not null) are applied."""

    model_config = ConfigDict(extra="ignore")

    name_suggestions: list[str] | None = None
    selected_name: str | None = None
    tagline: str | None = None
    alternate_taglines: list[str] | None = None
    target_audience: str | None = None
    tone: str | None = None
    positioning: str | None = None
    keywords: list[str] | None = None
    constraints: list[str] | None = None

    @field_validator(*LIST_FIELDS, mode="before")
    @classmethod
    def _lists(cls, v: Any) -> Any:
        return _to_list(v)

    @field_validator(*TEXT_FIELDS, mode="before")
    @classmethod
    def _texts(cls, v: Any) -> Any:
        v = _to_text(v)
        return v.strip() or None if isinstance(v, str) else v


class LLMTurn(BaseModel):
    """The JSON contract the chat model must return."""

    model_config = ConfigDict(extra="ignore")

    reply: str = Field(min_length=1)
    state_update: StateUpdate = Field(default_factory=StateUpdate)

    @field_validator("state_update", mode="before")
    @classmethod
    def _null_update(cls, v: Any) -> Any:
        return {} if v is None else v


class SummaryOutput(BaseModel):
    """The JSON contract for the summariser call."""

    summary: str = Field(min_length=1)


# ---------- API ----------


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, examples=["Fitness Brand"])
    description: str | None = Field(default=None, max_length=500)

    @field_validator("name", "description", mode="before")
    @classmethod
    def _strip(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v


class BrandOut(BaseModel):
    id: str
    name: str
    description: str | None
    state: BrandState
    message_count: int
    created_at: datetime
    updated_at: datetime


class BrandListItem(BaseModel):
    id: str
    name: str
    selected_name: str | None
    updated_at: datetime
    message_count: int


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class BrandContextOut(BaseModel):
    brand_id: str
    name: str
    description: str | None
    state: BrandState
    summary: str
    message_count: int
    recent_messages: list[MessageOut]


class ChatRequest(BaseModel):
    brand_id: UUID
    message: str = Field(min_length=1, examples=["Make it more premium"])

    @field_validator("message", mode="before")
    @classmethod
    def _check_message(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip()
            limit = get_settings().max_message_chars
            if len(v) > limit:
                raise ValueError(f"message must be at most {limit} characters")
        return v


class ChatResponse(BaseModel):
    response: str
    brand_id: str
    state: BrandState


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
