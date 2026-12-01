# Scaling plan: from 100 to 10,000 users

Goal: grow from about 100 to 10,000 users while keeping **speed, latency, cost and quality** where they
are today, and never weakening per-brand isolation.

All numbers below are planning estimates, not measurements, unless marked "measured".

## 1. Where we are today (about 100 users)

```
Browser -> Vercel (CDN for public/, one FastAPI function) -> Neon Postgres (pooled)
                                                          -> Groq (openai/gpt-oss-120b)
```

- Stateless API, one Groq call per chat turn (plus one summary call every few turns).
- Measured locally: about 2-3 s per chat turn, almost all of it the LLM call.
- No auth, no cache, no rate limiting, summaries on the request path.

## 2. Load estimate at 10,000 users

| Assumption | Value |
|---|---|
| Daily active users | 20% of 10,000 = 2,000 |
| Chat turns per active user per day | 15 |
| Chat turns per day | 30,000 |
| Average rate | 30,000 / 86,400 s = 0.35 turns/s |
| Peak rate (10x average) | about 3.5 turns/s |
| In-flight requests at peak (3 s each) | about 11, bursts to about 100 |
| Tokens per turn | about 3,000 in (system + state + summary + 12 messages) and 600 out |
| New message rows | 60,000/day, about 22 million/year |

Conclusion: the traffic itself is modest. The real pressure points are **LLM latency, LLM cost, LLM rate
limits, and correctness under concurrency** (two tabs writing to the same brand), not raw request volume.

## 3. Target architecture at 10,000 users

```mermaid
flowchart LR
    U[Users] --> CDN[CDN<br/>static UI]
    U --> LB[Load balancer<br/>L7, health checks, TLS]
    LB --> API1[API instance 1]
    LB --> API2[API instance 2]
    LB --> APIN[API instance N]
    API1 & API2 & APIN --> R[(Redis<br/>context cache,<br/>rate limits)]
    API1 & API2 & APIN --> PGB[PgBouncer]
    PGB --> PG[(Postgres primary)]
    PG --> RR[(Read replica)]
    API1 & API2 & APIN --> Q[[Queue]]
    Q --> W[Summary worker]
    W --> PGB
    API1 & API2 & APIN --> GW[LLM gateway]
    W --> GW
    GW --> G1[Groq gpt-oss-120b<br/>chat]
    GW --> G2[Groq gpt-oss-20b<br/>summaries, fallback]
```

### Server division (separation of workloads)

| Tier | Job | Scales by |
|---|---|---|
| CDN | Serves `public/` (HTML, JS, CSS) | Built in (Vercel edge) |
| Load balancer | TLS, routing, health checks on `/health`, no sticky sessions (API is stateless) | Managed |
| API instances | Validate, load context, call the LLM, write the turn | Horizontal autoscaling on concurrency |
| Summary worker | Folds old messages into the summary, off the request path | Queue depth |
| Postgres primary | All writes (brands, messages, state) | Vertical first |
| Read replica | `GET /brands`, `GET /brands/{id}/context` | Add replicas |
| Redis | Context cache, response cache, rate-limit counters | One small managed instance |

## 4. Speed and latency

| Technique | Effect |
|---|---|
| **Stream replies (SSE)** | First token in about 0.3-0.5 s instead of waiting 2-3 s for the full reply. Biggest perceived win. |
| **Async I/O** (`AsyncGroq`, async SQLAlchemy + asyncpg) | One instance holds hundreds of waiting LLM calls instead of one per worker thread. |
| **Context cache in Redis** | Key `ctx:{brand_id}:{state.version}` holds state + summary + last N messages; a cache hit skips 2-3 DB queries. Invalidated by the version bump on every write. |
| **Summaries off the request path** | The worker summarises after the turn is saved; no request ever pays for two LLM calls. |
| **Prompt prefix stability** | Static system prompt first, brand data after it, so provider-side prefix caching (where offered) can reuse it. |
| **Region co-location** | API, Postgres and Redis in the same region; one network hop of a few ms each. |

Latency targets (SLOs): p95 time to first token under 1 s, p95 full reply under 6 s, p99 non-LLM
endpoints under 200 ms, 99.9% monthly availability.

## 5. Cost

Groq list price for `openai/gpt-oss-120b`: $0.15 per million input tokens, $0.60 per million output tokens.

| Item | Estimate |
|---|---|
| One chat turn | 3,000 x $0.15/M + 600 x $0.60/M = about $0.0008 |
| 30,000 turns/day | about $24/day, about $730/month |
| Summary calls on `gpt-oss-20b` (half the price) | about 1 in 3 turns, small prompts: under $1/day |
| At 100 users (300 turns/day) | about $7/month |

Cost levers, in order of impact:

1. Cheaper model where quality allows: `gpt-oss-20b` for summaries and as fallback.
2. Bounded prompts: state + summary + last 12 messages, whatever the chat length (already built).
3. `max_tokens` caps and a word limit on replies (already built).
4. Response cache for exact repeats keyed `(brand_id, state.version, normalised message)`.
5. Per-user quotas (for example 200 turns/day) and token-bucket rate limits in Redis.
6. Infrastructure stays small: at this load the LLM bill dominates; servers, Postgres and Redis together
   are a fraction of it.

The free tiers used today do not cover 10,000 users: Groq's free rate limits, Neon's free compute and
Vercel Hobby (non-commercial) all need paid plans at that point.

## 6. Quality and isolation

| Concern | Plan |
|---|---|
| Multi-user isolation | Add auth and `user_id` on brands. Every query filters by `user_id` and `brand_id`; Postgres row-level security as a second guard. |
| Concurrent writes to one brand | Optimistic locking: the update succeeds only if `state.version` is unchanged (`UPDATE ... WHERE id = :id AND version = :v`); otherwise reload and retry once. |
| Answer quality | A fixed eval set of brand scenarios run in CI on every prompt change: constraint kept, required fields present, no leakage. Sample live turns for LLM-as-judge review. |
| Prompt changes | Version prompts; A/B test new versions on a small share of traffic. |
| LLM outages and 429s | LLM gateway with timeouts, retries with jitter, a circuit breaker, and fallback to `gpt-oss-20b`. Clean 502/503 to the user, nothing half-saved. |
| Observability | OpenTelemetry traces per request; dashboards for p50/p95 latency, error rate, tokens and cost per turn and per user, cache hit rate, queue depth. |

## 7. Database growth

- About 22 million message rows a year is comfortable for one Postgres with the existing
  `(brand_id, id)` index.
- PgBouncer in transaction mode keeps connections low as API instances scale out.
- Archive messages older than the summary window to cold storage after 12 months.
- Partition `messages` by hash of `brand_id`, and later shard by `user_id`, only well beyond 10,000 users.
- Replace `create_all` with Alembic migrations.

## 8. Rollout phases

| Phase | Users | Changes |
|---|---|---|
| 0 (today) | 100 | Serverless API, Neon, Groq. Free tiers. |
| 1 | 1,000 | Auth + `user_id`, per-user rate limits, streaming, async I/O, optimistic locking, observability, paid Groq tier. |
| 2 | 10,000 | Load-balanced container instances (or Vercel Pro), Redis context/response cache, read replica, queue + summary worker, LLM gateway with fallback, eval suite in CI. |
| Beyond | 100,000+ | Multi-region, partitioning/sharding, vector memory for long histories, dedicated LLM capacity. |
