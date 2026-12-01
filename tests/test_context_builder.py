from app.llm.prompts import SYSTEM_PROMPT
from app.schemas import BrandState, StateUpdate
from app.services.chat_service import merge_state
from app.services.context_builder import BrandContext, Turn, build_chat_messages


def _ctx(**kw) -> BrandContext:
    base = dict(
        name="Fitness Brand",
        description="Boutique gym",
        state=BrandState(tagline="Move with purpose.", constraints=["fitness"], version=1),
        summary="User wants a gym brand.",
        recent=[Turn("user", "I want a fitness brand"), Turn("assistant", "Here are ideas")],
    )
    base.update(kw)
    return BrandContext(**base)


def test_prompt_order_and_content():
    msgs = build_chat_messages(_ctx(), "Make it more premium")
    assert msgs[0] == {"role": "system", "content": SYSTEM_PROMPT}
    ws = msgs[1]["content"]
    assert msgs[1]["role"] == "system"
    assert ws.index("CURRENT BRAND STATE") < ws.index("CONVERSATION SUMMARY")
    assert "Move with purpose." in ws and "User wants a gym brand." in ws
    assert "Fitness Brand" in ws and "Boutique gym" in ws
    assert msgs[2:4] == [
        {"role": "user", "content": "I want a fitness brand"},
        {"role": "assistant", "content": "Here are ideas"},
    ]
    assert msgs[-1] == {"role": "user", "content": "Make it more premium"}


def test_prompt_is_pure_and_deterministic():
    ctx = _ctx()
    assert build_chat_messages(ctx, "x") == build_chat_messages(ctx, "x")


def test_empty_context_placeholders():
    msgs = build_chat_messages(_ctx(description=None, summary="", recent=[]), "hi")
    assert "(none)" in msgs[1]["content"] and "(no earlier turns)" in msgs[1]["content"]
    assert len(msgs) == 3


def test_system_prompt_rules():
    for rule in ("senior brand strategist", "constraint", "2-3 brand name", "other brand", "JSON"):
        assert rule in SYSTEM_PROMPT


def test_merge_state_versions():
    s0 = BrandState(tagline="A", keywords=["x"])
    s1 = merge_state(s0, StateUpdate(tagline="B"))
    assert (s1.tagline, s1.keywords, s1.version) == ("B", ["x"], 1)
    assert merge_state(s1, StateUpdate()).version == 1  # no change, no bump
