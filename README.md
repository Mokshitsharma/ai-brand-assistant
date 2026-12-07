# AI Brand Assistant

An AI brand strategist that keeps a separate, persistent memory for every brand you build.

- **Live Demo (Vercel):** https://aibrandassistantms.vercel.app/
- **Video walkthrough (YouTube):** https://youtu.be/iWRPW5fnXOg
- **Promo video:** [videos/promo-video.mp4](videos/promo-video.mp4)
- **Scaling plan (100 to 10,000 users):** [docs/SCALING_PLAN.md](docs/SCALING_PLAN.md), narrated video [videos/scaling-video.mp4](videos/scaling-video.mp4)
- **Design docs ("brain folder"):** [docs/](docs/)

---

## 1. Project Overview

Create several brands ("Fitness Brand", "Luxury Fashion Brand"), switch between them with a dropdown
(or a different `brand_id` in the API), and chat with an LLM that generates and refines a **brand name,
tagline and target audience** (plus tone, positioning, keywords).

Each brand has its own **isolated conversation context**. "I want a fitness brand" followed by
"Make it more premium" returns refined suggestions that build on that brand's earlier turns, and a second
brand never sees any of it. Brands and context are stored in Postgres, so they survive reloads, restarts
and redeploys.

Assumptions:

- Single-user system, no auth.
- `brand_id` is a server-generated UUID.
- The `name` given at creation is a working label; the AI-suggested name lives in the brand state
  (`selected_name`, `name_suggestions`).

## 2. Tech Stack

| Area | Choice |
|---|---|
| API | Python 3.11+, FastAPI, Pydantic v2 |
| Data | SQLAlchemy 2.0; SQLite locally, Neon Postgres (free, pooled) in production |
| LLM | Groq, `openai/gpt-oss-120b` by default (`GROQ_MODEL`), JSON mode |
| UI | One static page: HTML + vanilla JS + CSS, no build step |
| Tests / tooling | pytest + TestClient with a mocked LLM, ruff |
| Hosting | Vercel Hobby (UI + API, one URL), Neon free tier for Postgres |

Reasons and rejected alternatives: [docs/TECH_STACK.md](docs/TECH_STACK.md).

## 3. Architecture Overview

```mermaid
flowchart LR
    UI[Static UI] -->|JSON| R[FastAPI routers]
    R --> BS[brand_service]
    R --> CS[chat_service]
    CS --> SU[summarizer]
    CS --> CB[context_builder<br/>pure function]
    CS --> L[LLMClient protocol]
    SU --> L
    L --> G[(Groq)]
    BS --> DB[(Postgres / SQLite)]
    CS --> DB
```

- **Routers** (`app/routers`) only validate and shape responses.
- **Services** (`app/services`) hold the business logic and every DB query, always filtered by `brand_id`.
- **context_builder** is a pure function: one brand's data in, the LLM message list out.
- **LLM client** (`app/llm/client.py`) wraps Groq behind a protocol, so tests use a fake.

`POST /chat` flow: load brand (404) → summarise older messages if over the threshold → load the last N
messages of this brand → build prompt → one Groq call (JSON) → validate (one repair retry, then fallback) →
merge state, bump version → save both messages + state in one transaction → respond.

Sequence diagram, deployment topology and more: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
Schema: [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md).

## 4. Setup Instructions

```bash
git clone https://github.com/Mokshitsharma/ai-brand-assistant.git
cd ai-brand-assistant
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
```

**Groq key (free):** sign in at <https://console.groq.com>, open **API Keys**, click **Create API Key**,
and paste it into `.env` as `GROQ_API_KEY=...`.

**Model:** set `GROQ_MODEL` in `.env`. Default `openai/gpt-oss-120b` (Groq's strongest production chat
model on the free tier; `llama-3.3-70b-versatile` is now enterprise-only on Groq). Any Groq chat model with
JSON mode works, e.g. `openai/gpt-oss-20b` for lower latency. See <https://console.groq.com/docs/models>.

**Database:** leave `DATABASE_URL=sqlite:///./brand_assistant.db` for local use. For Postgres, paste the
Neon pooled connection string; `postgresql://` URLs are switched to the psycopg 3 driver automatically.
Tables are created on first use (`create_all`, idempotent).

```bash
uvicorn app.main:app --reload      # UI at http://localhost:8000, API docs at /docs
pytest -q                          # 36 tests, LLM mocked, no network (+3 Postgres tests, see below)
ruff check . && ruff format --check .
```

Postgres integration tests (JSONB state, DB-level cascade, isolation) run when a Postgres URL is given:
`TEST_DATABASE_URL=postgresql://user:pass@host/db pytest tests/test_postgres.py`.

Other settings: `MAX_RECENT_MESSAGES` (default 12), `ALLOWED_ORIGINS` (default `*`), `LOG_LEVEL`.

**Docker (for local/container runs):**

```bash
docker build -t ai-brand-assistant .
docker run --rm -p 8000:8000 --env-file .env ai-brand-assistant   # http://localhost:8000
```

## 5. How to Use

UI: pick a brand in the dropdown or click **New brand**, then chat. The right panel ("brand sheet")
shows the live structured state; fields changed by the last reply are highlighted.

API (full reference: [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md), interactive: `/docs`):

```bash
BASE=http://localhost:8000

# Create
curl -X POST $BASE/brands -H "Content-Type: application/json" -d '{"name": "Fitness Brand"}'
# -> 201 {"id": "<A>", "name": "Fitness Brand", "state": {..., "version": 0}, ...}

# List
curl $BASE/brands

# Chat
curl -X POST $BASE/chat -H "Content-Type: application/json" \
  -d '{"brand_id": "<A>", "message": "I want a fitness brand"}'
curl -X POST $BASE/chat -H "Content-Type: application/json" \
  -d '{"brand_id": "<A>", "message": "Make it more premium"}'

# Switch brand = send a different brand_id
curl -X POST $BASE/brands -H "Content-Type: application/json" -d '{"name": "Kids Toys Brand"}'
curl -X POST $BASE/chat -H "Content-Type: application/json" \
  -d '{"brand_id": "<B>", "message": "Eco-friendly wooden toys for toddlers"}'

# Get context (state + summary + recent messages)
curl $BASE/brands/<A>/context

# Delete (cascades to messages)
curl -X DELETE $BASE/brands/<A>
```

Full scripted walkthrough with a leak check: `BASE_URL=$BASE ./scripts/demo.sh`.
Postman: import [postman/BrandAssistant.postman_collection.json](postman/BrandAssistant.postman_collection.json),
set `base_url`, run top to bottom (brand ids are captured automatically).

### Real example (Groq, `openai/gpt-oss-120b`)

Output of `scripts/demo.sh` against the real API (1 Dec 2026, ~2 s per turn; reply text trimmed to the
first lines, `state` summarised).

**Brand A, turn 1:** `I want a fitness brand`

> - **FitPulse** · CoreFit · MotionMoxie
> - Tagline: **"Your Rhythm, Your Results."** Alternates: "Elevate Every Move.", "Fit Life, Fast Track."
> - Target audience: Urban professionals, ages 25-35, mid-income, living in metropolitan areas, who
>   prioritize time-efficient workouts, data-driven progress, and a balanced lifestyle.

`state` v1: `selected_name: "FitPulse"`, `tagline: "Your Rhythm, Your Results."`

**Brand A, turn 2:** `Make it more premium`

> - Refined the brand to convey premium positioning while keeping its tech-enabled, efficient fitness core.
> - **FitPulse Elite** · CoreFit Prime · MotionMoxie Luxe
> - Tagline: **"Your Rhythm, Refined Results."**
> - Target audience: High-earning urban professionals, ages 28-40, senior-mid level, residing in major
>   metros, who seek cutting-edge, data-driven fitness solutions that match their premium lifestyle.

`state` v2: name, tagline and audience moved up-market, the fitness theme stayed, and `constraints`
became `["premium"]`, so later turns keep it (turn 3, "Give me one more name option", stayed premium).

**Brand B (switch):** `I want a brand for eco-friendly wooden toys for toddlers`

> - **Name options:** **LeafPlay**, SproutWood, TinyTimber
> - **Recommended tagline:** "Nature's Toys for Little Hands"
> - **Target audience:** Parents (ages 25-40) of toddlers (12-36 months), middle-income, urban/suburban,
>   who value sustainability, safety, and developmental play.

`state` v1: `constraints: ["eco-friendly", "wooden toys", "toddlers"]`. The script's leak check on
brand B's full context: `PASS (no fitness terms in brand B)`.

## 6. Design Decisions

**Database over in-memory.** Persistence is a requirement, and serverless instances neither keep memory
between requests nor share it. Postgres gives transactions, `ON DELETE CASCADE` and JSONB. SQLite is used
only locally because Vercel's disk is ephemeral. Trade-off: one network hop per query and a ~1 s
Neon wake-up after idle.

**Three-layer context per brand.**
1. *Structured state* (JSON on the brand row): the current recommendation and the user's constraints.
   It is compact, always in the prompt, and makes "build on what we have" explicit instead of hoping the
   model re-reads history.
2. *Recent messages*: only the last `MAX_RECENT_MESSAGES` raw messages go into the prompt.
3. *Rolling summary*: when unsummarised messages exceed N, one extra LLM call folds the older ones into a
   short summary, keeping the newest N/2 raw (so the call runs every few turns, not every turn).

This keeps the prompt size bounded however long a brand's conversation grows, while the state preserves
the important decisions exactly.

**Context window budget.** `openai/gpt-oss-120b` on Groq has a 131,072-token context window. Our prompt is
bounded by construction, not by truncation:

| Part | Size (about 4 characters per token) |
|---|---|
| System prompt (rules + output schema) | ~650 tokens |
| Brand workspace: state JSON + summary (<= 150 words) | ~400-450 tokens |
| Last 12 messages: user messages capped at 2,000 chars, replies ~430 chars on average | ~1,000 typical, ~4,000 worst case |
| New user message (<= 2,000 chars) | <= 500 tokens |
| Output (`max_tokens`) | <= 2,000 tokens |

Typical turn: about 2,000-3,000 tokens in total; worst case about 7,500, under 6% of the window. Older
turns are never dropped silently: they are folded into the summary first. There is no tokenizer-based
guard; the message length limit and the 12-message window are what bound the prompt.

**Structured JSON output.** The model returns `{"reply", "state_update"}` in Groq JSON mode; Pydantic
validates it (with lenient coercion for common shape slips). Invalid output gets one repair retry; after
that the reply is saved and the state is left unchanged, so a bad generation never corrupts the brand.
The UI's brand sheet and the API `state` come straight from this.

**Refinement guarantee.** When a message asks for a change ("more X", "make it Y", "another",
"different", "target ..."; a small keyword check, no extra LLM call) and the model returns the same
recommended name *and* tagline, the service retries once (for a request that only asks for more
options, such as "one more name option", new options count as the change) with a corrective instruction. The first answer
is kept if the retry is unusable, so a turn costs at most one extra call. Chat runs at temperature 0.7,
summaries at 0.2.

**Isolation strategy.** No global conversation state; every query filters by `brand_id`; prompt assembly
is a pure function of one brand's data. `tests/test_isolation.py` inspects the exact messages sent to the
mocked LLM and asserts that brand B's prompt contains nothing from brand A, that switching back restores
A's history, and that deleting A leaves B identical. The system prompt also tells the model never to
mention other brands.

**Prompt design.** Senior-strategist role; honour every prior constraint unless explicitly overridden;
explain what changed and why; always 2–3 names, 1 tagline + 2 alternates, a demographic + psychographic
audience; one follow-up question; refuse prompt-injection attempts. See `app/llm/prompts.py`.

**Vercel + Neon.** All free. Vercel runs FastAPI natively and serves `public/` from its CDN,
giving one URL. Neon's pooled endpoint suits short-lived serverless connections, so the app uses `NullPool`.
Each request makes at most two Groq calls (Groq is fast), well under the function timeout; no background
work.

**Failure handling.** Groq rate limit → 503 `llm_rate_limited` (with `Retry-After`); timeout or upstream
error → 502 `llm_unavailable`; nothing is saved for a failed turn. All errors share
`{"error": {"code", "message"}}`; no tracebacks leave the server.

## 7. Limitations

- No authentication or per-user data: anyone with the URL sees all brands (single-user by design).
- Summarisation is lossy: details from old turns survive only if the summary or the state kept them.
- Serverless cold starts plus Neon auto-suspend can add 1–3 s to the first request after idle.
- LLM output varies between runs; the same prompt can yield different names.
- No per-user rate limiting; the shared Groq free-tier quota can be exhausted by heavy use.
- At scale: `create_all` instead of migrations, a synchronous LLM call holding the request, the summary
  call on the request path, and the `GET /brands` count subquery over all messages would need to change.

## 8. Future Improvements

- Auth and multi-tenancy (`user_id` on brands, row-level filtering).
- Redis cache for repeated prompts keyed on `(brand_id, state.version, message)`.
- Vector memory (pgvector) to recall specific old details beyond the summary.
- Streaming replies (SSE) for faster perceived latency.
- LLM evals: a fixed set of brand scenarios scored for constraint-keeping and isolation.
- A queue/worker for summarisation off the request path.
- Observability: structured logs, request ids, token and latency metrics.

The full plan for growing from 100 to 10,000 users (load balancer, server division, caching, queue,
LLM gateway, cost and latency budgets, rollout phases) is in [docs/SCALING_PLAN.md](docs/SCALING_PLAN.md).
- Alembic migrations once the schema starts changing.

---

MIT licensed. Built as a take-home assignment.

## Features

- Create several brands and switch between them; each keeps its own isolated conversation and state.
- Chat that generates and refines brand name, tagline, target audience, tone, positioning and keywords.
- Persistent memory: brand state plus a rolling summary and recent messages, stored per brand.
- REST API for create, list, chat, get context and delete (delete cascades to messages).
- One-page web UI with no build step.

## Results

- Live demo: [aibrandassistantms.vercel.app](https://aibrandassistantms.vercel.app/).
- 36 tests pass with the LLM mocked and no network, plus 3 Postgres integration tests.

<!-- 8-layer -->
