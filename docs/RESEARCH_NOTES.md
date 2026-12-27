# ai-brand-assistant: research notes

Detailed results, scope and next steps. The overview is in the [README](../README.md).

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
LLM gateway, cost and latency budgets, rollout phases) is in [docs/SCALING_PLAN.md](../docs/SCALING_PLAN.md).
- Alembic migrations once the schema starts changing.
