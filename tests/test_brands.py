import uuid


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_create_brand_returns_201_and_empty_state(client):
    r = client.post("/brands", json={"name": "Fitness Brand"})
    assert r.status_code == 201
    body = r.json()
    uuid.UUID(body["id"])
    assert body["name"] == "Fitness Brand"
    assert body["state"]["version"] == 0
    assert body["state"]["name_suggestions"] == []
    assert body["message_count"] == 0


def test_create_brand_validation(client):
    for payload in ({}, {"name": ""}, {"name": "   "}, {"name": "x" * 101}):
        r = client.post("/brands", json=payload)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "validation_error"


def test_list_brands(client, make_brand):
    a = make_brand("Fitness Brand")
    b = make_brand("Toy Brand")
    client.post("/chat", json={"brand_id": a, "message": "hi"})
    r = client.get("/brands")
    assert r.status_code == 200
    items = {i["id"]: i for i in r.json()}
    assert set(items) == {a, b}
    assert items[a]["message_count"] == 2
    assert items[b]["message_count"] == 0
    assert r.json()[0]["id"] == a  # most recently active first
    assert set(items[a]) == {"id", "name", "selected_name", "updated_at", "message_count"}


def test_get_brand_and_404(client, make_brand):
    a = make_brand("Fitness Brand", "Gym")
    assert client.get(f"/brands/{a}").json()["description"] == "Gym"
    r = client.get(f"/brands/{uuid.uuid4()}")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "brand_not_found"
    assert client.get("/brands/not-a-uuid").status_code == 422


def test_context_returns_state_summary_messages(client, make_brand):
    a = make_brand("Fitness Brand")
    client.post("/chat", json={"brand_id": a, "message": "I want a fitness brand"})
    r = client.get(f"/brands/{a}/context")
    assert r.status_code == 200
    body = r.json()
    assert body["summary"] == ""
    assert body["state"]["tagline"] == "Default tagline"
    assert [m["role"] for m in body["recent_messages"]] == ["user", "assistant"]
    assert body["recent_messages"][0]["content"] == "I want a fitness brand"
    assert client.get(f"/brands/{a}/context?limit=1").json()["recent_messages"][0]["role"] == (
        "assistant"
    )


def test_delete_brand_cascades(client, make_brand):
    a = make_brand("Fitness Brand")
    client.post("/chat", json={"brand_id": a, "message": "hi"})
    assert client.delete(f"/brands/{a}").status_code == 204
    assert client.get(f"/brands/{a}").status_code == 404
    assert client.delete(f"/brands/{a}").status_code == 404

    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import Message

    with SessionLocal() as s:
        assert s.scalar(select(func.count(Message.id)).where(Message.brand_id == a)) == 0
