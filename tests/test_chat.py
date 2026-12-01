import json
import uuid

import groq
import httpx

from app.errors import LLMInvalidOutput, LLMRateLimited, LLMUnavailable
from app.llm.client import GroqClient
from tests.conftest import turn_json


def test_chat_returns_response_and_state(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    llm.responder = lambda _m: turn_json(
        "Three directions for you.",
        name_suggestions=["Apex Form", "Kinetiq"],
        selected_name="Apex Form",
        tagline="Move with purpose.",
        target_audience="Urban professionals 25-40 who value efficient training",
        constraints=["fitness"],
    )
    r = client.post("/chat", json={"brand_id": a, "message": "I want a fitness brand"})
    assert r.status_code == 200
    body = r.json()
    assert body["response"] == "Three directions for you."
    assert body["brand_id"] == a
    assert body["state"]["selected_name"] == "Apex Form"
    assert body["state"]["version"] == 1
    assert client.get("/brands").json()[0]["selected_name"] == "Apex Form"


def test_conversation_evolves_with_prior_turns_and_state(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    llm.responder = lambda _m: turn_json(
        "v1", tagline="Move with purpose.", constraints=["fitness"]
    )
    client.post("/chat", json={"brand_id": a, "message": "I want a fitness brand"})
    llm.responder = lambda _m: turn_json(
        "v2", tagline="Strength, refined.", constraints=["fitness", "premium"]
    )
    r = client.post("/chat", json={"brand_id": a, "message": "Make it more premium"})

    second_prompt = llm.calls[-1]
    text = json.dumps(second_prompt)
    assert "Move with purpose." in text  # previous state is in the prompt
    assert any(m["content"] == "I want a fitness brand" for m in second_prompt)
    assert second_prompt[-1] == {"role": "user", "content": "Make it more premium"}
    state = r.json()["state"]
    assert state["tagline"] == "Strength, refined."
    assert state["constraints"] == ["fitness", "premium"]
    assert state["version"] == 2


def test_partial_update_keeps_other_fields(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    llm.responder = lambda _m: turn_json("v1", tagline="T1", tone="bold")
    client.post("/chat", json={"brand_id": a, "message": "start"})
    llm.responder = lambda _m: turn_json("v2", tagline="T2")
    state = client.post("/chat", json={"brand_id": a, "message": "new tagline"}).json()["state"]
    assert state["tagline"] == "T2"
    assert state["tone"] == "bold"


def test_message_validation(client, make_brand):
    a = make_brand("Fitness Brand")
    for msg in ("", "   ", "x" * 2001):
        r = client.post("/chat", json={"brand_id": a, "message": msg})
        assert r.status_code == 422, msg
        assert r.json()["error"]["code"] == "validation_error"
    assert client.post("/chat", json={"brand_id": "123", "message": "hi"}).status_code == 422


def test_chat_unknown_brand_404(client):
    r = client.post("/chat", json={"brand_id": str(uuid.uuid4()), "message": "hi"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "brand_not_found"


def test_invalid_json_retries_once_then_succeeds(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    outputs = iter(["not json", turn_json("fixed", tagline="Fixed tagline")])
    llm.responder = lambda _m: next(outputs)
    r = client.post("/chat", json={"brand_id": a, "message": "hi"})
    assert r.status_code == 200
    assert r.json()["response"] == "fixed"
    assert len(llm.calls) == 2
    assert "not valid for the required format" in llm.calls[1][-1]["content"]


def test_invalid_twice_falls_back_and_keeps_state(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    llm.responder = lambda _m: turn_json("v1", tagline="Keep me")
    client.post("/chat", json={"brand_id": a, "message": "start"})
    llm.responder = lambda _m: json.dumps({"reply": "Plain answer", "state_update": "oops"})
    r = client.post("/chat", json={"brand_id": a, "message": "again"})
    assert r.status_code == 200
    assert r.json()["response"] == "Plain answer"
    assert r.json()["state"]["tagline"] == "Keep me"
    assert r.json()["state"]["version"] == 1
    assert len(llm.calls) == 3


def test_groq_json_validate_failed_triggers_retry(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    calls = {"n": 0}

    def responder(_m):
        calls["n"] += 1
        if calls["n"] == 1:
            raise LLMInvalidOutput("bad", raw='{"reply": broken')
        return turn_json("ok")

    llm.responder = responder
    assert client.post("/chat", json={"brand_id": a, "message": "hi"}).json()["response"] == "ok"


def test_lenient_state_shapes(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    llm.responder = lambda _m: turn_json(
        "ok",
        target_audience={"demographics": "25-40", "psychographics": "driven"},
        keywords="strength",
    )
    state = client.post("/chat", json={"brand_id": a, "message": "hi"}).json()["state"]
    assert state["target_audience"] == "demographics: 25-40; psychographics: driven"
    assert state["keywords"] == ["strength"]


def test_llm_errors_return_clean_json_and_save_nothing(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    cases = [
        (LLMRateLimited("busy", headers={"Retry-After": "7"}), 503, "llm_rate_limited"),
        (LLMUnavailable("timeout"), 502, "llm_unavailable"),
    ]
    for exc, status, code in cases:

        def boom(_m, exc=exc):
            raise exc

        llm.responder = boom
        r = client.post("/chat", json={"brand_id": a, "message": "hi"})
        assert r.status_code == status
        assert r.json()["error"]["code"] == code
    assert client.get(f"/brands/{a}").json()["message_count"] == 0


def test_groq_client_maps_sdk_errors(monkeypatch):
    c = GroqClient("k", "m", 5)
    req = httpx.Request("POST", "https://api.groq.com")

    def raise_(exc):
        def _f(**_kw):
            raise exc

        return _f

    rate = groq.RateLimitError(
        "rl", response=httpx.Response(429, request=req, headers={"retry-after": "3"}), body=None
    )
    monkeypatch.setattr(c._client.chat.completions, "create", raise_(rate))
    try:
        c.complete_json([])
    except LLMRateLimited as e:
        assert e.headers == {"Retry-After": "3"}
    else:
        raise AssertionError("expected LLMRateLimited")

    monkeypatch.setattr(c._client.chat.completions, "create", raise_(groq.APITimeoutError(req)))
    try:
        c.complete_json([])
    except LLMUnavailable:
        pass
    else:
        raise AssertionError("expected LLMUnavailable")


def test_missing_api_key_returns_503(client, make_brand, monkeypatch):
    from app.config import get_settings
    from app.llm.client import get_llm_client
    from app.main import app

    a = make_brand("Fitness Brand")
    app.dependency_overrides.pop(get_llm_client)
    monkeypatch.setattr(get_settings(), "groq_api_key", "")
    r = client.post("/chat", json={"brand_id": a, "message": "hi"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "llm_not_configured"


def test_summarisation_when_threshold_crossed(client, llm, make_brand):
    """MAX_RECENT_MESSAGES=6 in tests: the 4th turn sees 6 stored messages, the 5th sees 8 > 6."""
    a = make_brand("Fitness Brand")

    def responder(messages):
        if "running memory" in messages[0]["content"]:
            return json.dumps({"summary": "User wants a premium fitness brand."})
        return turn_json("ok")

    llm.responder = responder
    for i in range(4):
        client.post("/chat", json={"brand_id": a, "message": f"turn {i}"})
    assert len(llm.calls) == 4  # no summary yet
    client.post("/chat", json={"brand_id": a, "message": "turn 4"})
    assert len(llm.calls) == 6  # one summary call + one chat call

    ctx = client.get(f"/brands/{a}/context").json()
    assert ctx["summary"] == "User wants a premium fitness brand."
    chat_prompt = llm.calls[-1]
    assert "User wants a premium fitness brand." in chat_prompt[1]["content"]
    history = chat_prompt[2:-1]
    assert len(history) == 3  # newest 3 (= 6 // 2) unsummarised raw messages
    assert "turn 0" not in json.dumps(history)


def test_summary_failure_does_not_break_chat(client, llm, make_brand):
    a = make_brand("Fitness Brand")

    def responder(messages):
        if "running memory" in messages[0]["content"]:
            raise LLMUnavailable("down")
        return turn_json("ok")

    llm.responder = responder
    for i in range(5):
        assert client.post("/chat", json={"brand_id": a, "message": f"t{i}"}).status_code == 200
    assert client.get(f"/brands/{a}/context").json()["summary"] == ""
    assert len(llm.calls[-1][2:-1]) == 6  # falls back to the last N raw messages


def test_unchanged_refinement_triggers_exactly_one_retry(client, llm, make_brand):
    a = make_brand("Kids Toys Brand")
    llm.responder = lambda _m: turn_json("v1", selected_name="Tiny Oak", tagline="Play that grows.")
    client.post("/chat", json={"brand_id": a, "message": "Wooden toys for toddlers"})

    def responder(messages):
        if "you returned the same name and tagline" in messages[-1]["content"]:
            return turn_json(
                "Revised.", selected_name="Giggle Grove", tagline="Joy in every block."
            )
        return turn_json("Same again.", selected_name="Tiny Oak", tagline="Play that grows.")

    llm.responder = responder
    r = client.post("/chat", json={"brand_id": a, "message": "Make it more playful"})
    assert len(llm.calls) == 3  # turn 1 + refinement + exactly one corrective retry
    retry_prompt = llm.calls[-1]
    assert retry_prompt[-2] == {"role": "assistant", "content": "Same again."}
    body = r.json()
    assert body["response"] == "Revised."
    assert (body["state"]["selected_name"], body["state"]["tagline"]) == (
        "Giggle Grove",
        "Joy in every block.",
    )
    assert body["state"]["version"] == 2


def test_retry_happens_only_once_even_if_still_unchanged(client, llm, make_brand):
    a = make_brand("Kids Toys Brand")
    llm.responder = lambda _m: turn_json(
        "same", selected_name="Tiny Oak", tagline="Play that grows."
    )
    client.post("/chat", json={"brand_id": a, "message": "Wooden toys"})
    client.post("/chat", json={"brand_id": a, "message": "Make it more playful"})
    assert len(llm.calls) == 3


def test_non_refinement_message_does_not_retry(client, llm, make_brand):
    a = make_brand("Kids Toys Brand")
    llm.responder = lambda _m: turn_json("ok", selected_name="Tiny Oak", tagline="Play that grows.")
    client.post("/chat", json={"brand_id": a, "message": "Wooden toys"})
    client.post("/chat", json={"brand_id": a, "message": "thanks"})
    assert len(llm.calls) == 2


def test_refinement_heuristic():
    from app.services.chat_service import is_refinement

    for m in (
        "Make it more playful",
        "make it premium",
        "Give me another tagline",
        "Change the name",
        "Something different please",
        "Target working women in metro cities",
    ):
        assert is_refinement(m), m
    for m in ("thanks", "I want a fitness brand", "Wooden toys for toddlers", "Looks great"):
        assert not is_refinement(m), m


def test_new_options_alone_satisfy_a_refinement(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    llm.responder = lambda _m: turn_json(
        "v1",
        selected_name="PulseElite",
        tagline="Elevate.",
        name_suggestions=["PulseElite", "Kinetiq"],
    )
    client.post("/chat", json={"brand_id": a, "message": "I want a premium fitness brand"})
    llm.responder = lambda _m: turn_json(
        "v2",
        selected_name="PulseElite",
        tagline="Elevate.",
        name_suggestions=["PulseElite", "Kinetiq", "Atelier Strength"],
    )
    r = client.post("/chat", json={"brand_id": a, "message": "Give me one more name option"})
    assert len(llm.calls) == 2  # no forced rename
    assert r.json()["state"]["selected_name"] == "PulseElite"


def test_new_options_do_not_satisfy_a_direction_change(client, llm, make_brand):
    a = make_brand("Fitness Brand")
    llm.responder = lambda _m: turn_json(
        "v1", selected_name="PeakPulse", tagline="Elevate.", name_suggestions=["PeakPulse"]
    )
    client.post("/chat", json={"brand_id": a, "message": "I want a fitness brand"})
    llm.responder = lambda _m: turn_json(
        "v2", selected_name="PeakPulse", tagline="Elevate.", name_suggestions=["PeakPulse", "Lux"]
    )
    client.post("/chat", json={"brand_id": a, "message": "Make it more premium"})
    assert len(llm.calls) == 3  # same name + tagline on a direction change -> one retry


def test_options_heuristic():
    from app.services.chat_service import is_options_request

    for m in ("Give me one more name option", "another tagline please", "Show alternatives"):
        assert is_options_request(m), m
    for m in ("Make it more premium", "Make it more playful", "Target working women"):
        assert not is_options_request(m), m
