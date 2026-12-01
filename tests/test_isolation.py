"""Context isolation: nothing from brand A may reach brand B's prompt or data."""

import json

from tests.conftest import turn_json

A_MARKERS = ["fitness", "premium", "Apex Form", "Strength, refined.", "gym"]


def _scripted(llm):
    """Answer like a model would, based only on what is in the prompt it receives."""

    def responder(messages):
        prompt = json.dumps(messages).lower()
        if "toy" in prompt:
            return turn_json(
                "Playful directions for toddlers.",
                name_suggestions=["Tiny Oak", "Bloom Blocks"],
                selected_name="Tiny Oak",
                tagline="Play that grows with them.",
                constraints=["kids toys", "eco-friendly"],
            )
        return turn_json(
            "Premium fitness directions.",
            name_suggestions=["Apex Form", "Kinetiq"],
            selected_name="Apex Form",
            tagline="Strength, refined.",
            constraints=["fitness", "premium"],
        )

    llm.responder = responder


def test_prompt_for_b_contains_nothing_from_a(client, llm, make_brand):
    _scripted(llm)
    a = make_brand("Fitness Brand", "premium gym")
    b = make_brand("Kids Toys Brand", "wooden toys")

    client.post("/chat", json={"brand_id": a, "message": "I want a fitness brand"})
    client.post("/chat", json={"brand_id": a, "message": "Make it more premium"})
    client.post("/chat", json={"brand_id": b, "message": "Wooden toys for toddlers"})
    client.post("/chat", json={"brand_id": a, "message": "More gym names please"})
    client.post("/chat", json={"brand_id": b, "message": "Make it more playful"})

    b_prompts = [c for c in llm.calls if "Kids Toys Brand" in json.dumps(c)]
    assert len(b_prompts) == 2
    for prompt in b_prompts:
        text = json.dumps(prompt[1:]).lower()  # [0] is the shared, static system prompt
        for marker in A_MARKERS:
            assert marker.lower() not in text, f"leaked {marker!r} into brand B prompt"

    a_prompts = [c for c in llm.calls if "Fitness Brand" in json.dumps(c)]
    assert len(a_prompts) == 3
    for prompt in a_prompts:
        text = json.dumps(prompt).lower()
        assert "toddler" not in text and "tiny oak" not in text

    b_ctx = client.get(f"/brands/{b}/context").json()
    assert b_ctx["state"]["selected_name"] == "Tiny Oak"
    assert "premium" not in json.dumps(b_ctx).lower()
    assert [m["content"] for m in b_ctx["recent_messages"] if m["role"] == "user"] == [
        "Wooden toys for toddlers",
        "Make it more playful",
    ]


def test_switching_back_restores_a_context(client, llm, make_brand):
    _scripted(llm)
    a = make_brand("Fitness Brand")
    b = make_brand("Kids Toys Brand")
    client.post("/chat", json={"brand_id": a, "message": "I want a fitness brand"})
    client.post("/chat", json={"brand_id": b, "message": "toys"})
    client.post("/chat", json={"brand_id": a, "message": "Make it more premium"})

    last_a_prompt = llm.calls[-1]
    history = [m["content"] for m in last_a_prompt[2:-1]]
    assert history == ["I want a fitness brand", "Premium fitness directions."]


def test_deleting_a_does_not_touch_b(client, llm, make_brand):
    _scripted(llm)
    a = make_brand("Fitness Brand")
    b = make_brand("Kids Toys Brand")
    client.post("/chat", json={"brand_id": a, "message": "fitness"})
    client.post("/chat", json={"brand_id": b, "message": "toys"})
    before = client.get(f"/brands/{b}/context").json()

    assert client.delete(f"/brands/{a}").status_code == 204
    after = client.get(f"/brands/{b}/context").json()
    assert after == before
    assert [x["id"] for x in client.get("/brands").json()] == [b]
