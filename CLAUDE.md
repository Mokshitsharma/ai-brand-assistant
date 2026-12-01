# CLAUDE.md: project conventions for AI agents

AI Brand Assistant: FastAPI + SQLAlchemy 2 + Groq. Multi-brand chat with strictly isolated context.
Start with `docs/ARCHITECTURE.md`.

## Rules

- **Isolation is the top requirement.** Every DB query on messages or brands filters by `brand_id`.
  No module-level or global conversation state. `context_builder.build_chat_messages()` stays a pure
  function of one brand's `BrandContext`.
- Routers stay thin: validation and response shaping only. Business logic lives in `app/services/`.
- All LLM access goes through the `LLMClient` protocol (`app/llm/client.py`); tests use a fake client.
  Tests never make network calls.
- One Groq call per chat turn (plus one summary call only when the threshold is crossed). No background
  tasks or threads (Vercel kills them).
- Messages and state of one turn are written in one transaction.
- Errors leave the API as `{"error": {"code", "message"}}`; never return a traceback.
- Type hints everywhere; docstrings on services; no prints, no TODOs, no dead code.

## Commands

```bash
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # Windows
uvicorn app.main:app --reload
pytest -q
ruff check . && ruff format --check .
```

## Layout

- `app/main.py` app factory + Vercel entrypoint (`app`); mounts `public/` only when not on Vercel.
- `public/` static UI (Vercel serves it from the CDN).
- `docs/` brain folder: PRD, design, architecture, schema, API, flows, acceptance criteria.
