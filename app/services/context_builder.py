"""Pure prompt assembly. Input: the data of ONE brand. Output: the message list for the LLM.

No database access, no globals: whatever is not in the given BrandContext cannot reach the prompt.
"""

import json
from dataclasses import dataclass, field

from app.llm.prompts import (
    REPAIR_INSTRUCTION,
    SUMMARY_SYSTEM_PROMPT,
    SUMMARY_USER_TEMPLATE,
    SYSTEM_PROMPT,
    WORKSPACE_TEMPLATE,
)
from app.schemas import BrandState

ChatMessage = dict[str, str]


@dataclass(frozen=True)
class Turn:
    """A stored message reduced to what the prompt needs."""

    role: str
    content: str


@dataclass(frozen=True)
class BrandContext:
    """Everything the prompt may know about one brand."""

    name: str
    description: str | None
    state: BrandState
    summary: str
    recent: list[Turn] = field(default_factory=list)


def build_chat_messages(ctx: BrandContext, user_message: str) -> list[ChatMessage]:
    """System rules, brand workspace (state + summary), recent turns, then the new message."""
    state = ctx.state.model_dump(exclude={"version"})
    workspace = WORKSPACE_TEMPLATE.format(
        name=ctx.name,
        description=ctx.description or "(none)",
        version=ctx.state.version,
        state_json=json.dumps(state, ensure_ascii=False, indent=2),
        summary=ctx.summary or "(no earlier turns)",
    )
    messages: list[ChatMessage] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "system", "content": workspace},
    ]
    messages += [{"role": t.role, "content": t.content} for t in ctx.recent]
    messages.append({"role": "user", "content": user_message})
    return messages


def build_repair_messages(
    original: list[ChatMessage], bad_output: str, error: str
) -> list[ChatMessage]:
    """Original prompt plus the invalid answer and an instruction to fix the format."""
    return [
        *original,
        {"role": "assistant", "content": bad_output or "(empty)"},
        {"role": "user", "content": REPAIR_INSTRUCTION.format(error=error[:200])},
    ]


def build_summary_messages(existing_summary: str, turns: list[Turn]) -> list[ChatMessage]:
    """Prompt that folds `turns` into the existing summary of the same brand."""
    transcript = "\n".join(f"{t.role}: {t.content}" for t in turns)
    return [
        {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": SUMMARY_USER_TEMPLATE.format(
                summary=existing_summary or "(empty)", transcript=transcript
            ),
        },
    ]
