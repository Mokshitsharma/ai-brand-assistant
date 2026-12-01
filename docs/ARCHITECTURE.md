# Architecture

## Layers

| Layer | Files | Responsibility |
|---|---|---|
| HTTP | `app/routers/*.py`, `app/main.py` | Parse/validate requests, call a service, shape the response, map errors to JSON. No business logic. |
| Services | `app/services/brand_service.py`, `chat_service.py`, `summarizer.py` | Business rules, transactions, every DB query (always filtered by `brand_id`). |
| Prompting | `app/services/context_builder.py`, `app/llm/prompts.py` | **Pure** functions: one brand's data in, a list of chat messages out. |
| LLM | `app/llm/client.py` | Thin Groq wrapper behind the `LLMClient` protocol, maps Groq errors to app errors. Mocked in tests. |
| Data | `app/models.py`, `app/db.py` | SQLAlchemy models, engine and session factory. |
| UI | `public/` | Static page that calls the JSON API on the same origin. |

## Component diagram

```mermaid
flowchart LR
    UI[Static UI<br/>public/index.html] -->|fetch JSON| R[FastAPI routers]
    R --> BS[brand_service]
    R --> CS[chat_service]
    CS --> BS
    CS --> SU[summarizer]
    CS --> CB[context_builder<br/>pure]
    CB --> P[prompts]
    SU --> P
    CS --> L[LLMClient protocol]
    SU --> L
    L --> G[(Groq API)]
    BS --> DB[(Postgres / SQLite)]
    CS --> DB
```

## `/chat` sequence

```mermaid
sequenceDiagram
    participant U as UI / client
    participant R as chat router
    participant C as chat_service
    participant S as summarizer
    participant B as context_builder
    participant L as Groq
    participant D as DB
    U->>R: POST /chat {brand_id, message}
    R->>C: handle_chat(brand_id, message)
    C->>D: SELECT brand WHERE id = brand_id (404 if none)
    C->>S: maybe_summarize(brand)
    alt unsummarised messages > N
        S->>D: SELECT oldest unsummarised WHERE brand_id
        S->>L: summarise (1 extra call)
        S-->>C: brand.summary updated (not yet committed)
    end
    C->>D: SELECT last N messages WHERE brand_id AND id > summarized_upto_id
    C->>B: build_chat_messages(context of THIS brand, message)
    B-->>C: [system, brand workspace, recent turns, new message]
    C->>L: chat completion, JSON mode
    alt invalid JSON / schema
        C->>L: one repair retry
    end
    C->>D: INSERT user + assistant messages, UPDATE state (version+1), COMMIT (one transaction)
    C-->>R: reply + state
    R-->>U: 200 {response, brand_id, state}
```

## Context management

Three layers per brand:

1. **Structured state** (`brands.state`, JSON): the current recommendation (names, tagline, audience,
   tone, positioning, keywords, constraints, version). This is the compact "truth" the model must build on.
2. **Recent messages** (`messages` table): only the last `MAX_RECENT_MESSAGES` (default 12) unsummarised
   messages go into the prompt verbatim.
3. **Rolling summary** (`brands.summary`): when unsummarised messages exceed N, the older ones are folded
   into the summary with one LLM call, keeping the newest N/2 raw. Hysteresis means the summary call runs
   about every third turn, not on every turn. `brands.summarized_upto_id` marks the last folded message.

Prompt order: system rules + output schema → brand workspace (label, description, CURRENT BRAND STATE JSON,
CONVERSATION SUMMARY) → recent turns → new user message.

## Isolation strategy

- No module-level conversation state. The only module-level objects are the DB engine and the Groq client
  (stateless).
- Every query in the services filters by `brand_id`.
- `build_chat_messages()` is a pure function of one `BrandContext`; it cannot reach other brands.
- Tests inspect the exact messages sent to the mocked LLM and assert that brand B's prompt contains nothing
  from brand A, and that deleting A leaves B intact.

## LLM integration

- One chat completion per turn, JSON mode, temperature 0.7, `max_tokens` 2000, `reasoning_effort` low, client timeout 25 s.
- Output contract: `{"reply": str, "state_update": {partial state}}`, validated by Pydantic (lenient coercion
  for common shape slips, e.g. audience returned as an object).
- Invalid output: one retry with a repair instruction; then fallback (save the reply text, keep the state).
- Errors: rate limit → 503 (`llm_rate_limited`), timeout/connection/upstream → 502 (`llm_unavailable`),
  missing key → 503 (`llm_not_configured`).

## Deployment topology

```mermaid
flowchart LR
    Browser --> V[Vercel<br/>public/ on CDN + FastAPI function]
    Browser --> H[HF Space<br/>Docker, uvicorn :7860]
    V --> N[(Neon Postgres<br/>pooled endpoint)]
    H --> N
    V --> G[(Groq)]
    H --> G
```

- Vercel: `app/main.py` is the FastAPI entrypoint; `public/` is served by the CDN. One engine per instance
  with `NullPool` (Neon's PgBouncer does the pooling). No background tasks.
- HF Space: same code in a Docker image; FastAPI also serves `public/` itself.
- Tables are created with `create_all()` on first DB use per instance (idempotent).
