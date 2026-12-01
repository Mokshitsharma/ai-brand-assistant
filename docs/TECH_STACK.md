# Tech stack and why

| Layer | Choice | Why this over alternatives |
|---|---|---|
| Language | Python 3.11+ | Mature LLM SDKs, fast to write, type hints. |
| Web framework | FastAPI | Pydantic validation, automatic OpenAPI docs at `/docs`, first-class on Vercel. Flask needs extra libraries for both. |
| Validation | Pydantic v2 | Validates requests, responses **and** the LLM's JSON output with one model layer. |
| ORM | SQLAlchemy 2.0 | Same code runs on SQLite and Postgres; typed `Mapped[]` models. |
| Schema creation | `metadata.create_all()` on startup | Idempotent, zero migration tooling for a two-table schema. Alembic would be the next step when the schema starts changing. |
| DB (local) | SQLite | No setup; a file in the project folder. |
| DB (prod) | Neon Postgres, free tier, pooled connection | Serverless function disks are ephemeral, so SQLite data would vanish. Neon is free, managed, and its PgBouncer pooler suits many short-lived serverless connections. |
| Postgres driver | psycopg 3 (binary) | Current driver, prebuilt wheels, works on Vercel and in Docker. |
| LLM | Groq, `openai/gpt-oss-120b` (configurable via `GROQ_MODEL`) | Free tier, very fast inference (keeps requests well under serverless timeouts), Groq's strongest current production chat model, JSON mode. `llama-3.3-70b-versatile` was the first choice, but Groq now lists it as an enterprise model and free keys get `model_not_found`; it still works by setting `GROQ_MODEL` on an account that has access. |
| LLM output | Groq JSON mode (`response_format={"type":"json_object"}`) + Pydantic | Works with every Groq chat model. Pydantic adds the schema check that JSON mode alone does not give. |
| UI | One static page: HTML + vanilla JS + CSS | No build step, served from the same origin as the API, fast to load. React would add tooling with no benefit at this size. |
| Tests | pytest + FastAPI `TestClient`, LLM mocked | Deterministic, no network, runs in seconds. |
| Lint/format | ruff | One fast tool for both. |
| Hosting (primary) | Vercel Hobby | Free, Git-based deploys, native FastAPI support, static files from `public/` on the CDN, one URL for UI + API. |
| Container | Dockerfile (python:3.11-slim + uvicorn) | For local/container runs: `docker build` + `docker run --env-file .env`. Not used by the Vercel deploy. |
| Hosting (alternative considered) | Hugging Face Spaces | Considered as a backup host, but its compute (Docker) Spaces now need a paid plan; Vercel + Neon keeps the project at zero cost. |

## Storage options considered

| Option | Verdict |
|---|---|
| In-memory dict | Fails persistence; lost on every restart and not shared between serverless instances. |
| SQLite in production | Disk on Vercel is ephemeral or read-only; data would vanish. Used locally only. |
| JSON files | Same ephemeral-disk problem, no transactions. |
| Redis | Good for cache, weak for relational data (brand → messages). Paid or limited free tiers. |
| **Postgres (Neon)** | Relational, transactional, `ON DELETE CASCADE`, JSONB for the state, free tier. **Chosen.** |

Trade-offs: a network hop per query (a few ms inside the same region), Neon free-tier compute
auto-suspends, so the first request after idle can take ~1 s longer.
