"""Test setup: in-memory SQLite, fake LLM, fresh tables per test. No network calls."""

import json
import os
from collections.abc import Callable

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["GROQ_API_KEY"] = "test-key"
os.environ["MAX_RECENT_MESSAGES"] = "6"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db as db_module  # noqa: E402
from app.llm.client import get_llm_client  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


def turn_json(reply: str = "Here is a direction.", **state) -> str:
    return json.dumps({"reply": reply, "state_update": state})


class FakeLLM:
    """Records every prompt; answers with a scripted responder (default: a valid turn)."""

    def __init__(self) -> None:
        self.calls: list[list[dict[str, str]]] = []
        self.responder: Callable[[list[dict[str, str]]], str] = lambda _m: turn_json(
            tagline="Default tagline"
        )

    def complete_json(self, messages, *, temperature=0.7, max_tokens=1200) -> str:
        self.calls.append(messages)
        return self.responder(messages)


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def client(llm: FakeLLM):
    Base.metadata.drop_all(db_module.engine)
    Base.metadata.create_all(db_module.engine)
    app.dependency_overrides[get_llm_client] = lambda: llm
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def make_brand(client: TestClient):
    def _make(name: str, description: str | None = None) -> str:
        r = client.post("/brands", json={"name": name, "description": description})
        assert r.status_code == 201
        return r.json()["id"]

    return _make
