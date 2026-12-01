# API documentation

Base URL: `http://localhost:8000` locally, or the live URL. Interactive docs: `/docs`.
All bodies are JSON. All errors share one shape:

```json
{"error": {"code": "brand_not_found", "message": "Brand 3f2b... not found"}}
```

| Status | code | When |
|---|---|---|
| 404 | `brand_not_found` | unknown `brand_id` |
| 404 | `not_found` | unknown route |
| 422 | `validation_error` | bad body, malformed UUID, empty or >2000-char message |
| 502 | `llm_unavailable` | Groq timeout, connection error, upstream error |
| 503 | `llm_rate_limited` | Groq rate limit (has `Retry-After`) |
| 503 | `llm_not_configured` | `GROQ_API_KEY` missing |
| 500 | `internal_error` | anything unexpected (no traceback is returned) |

## GET /health

```bash
curl http://localhost:8000/health
```
`200 {"status": "ok", "model": "llama-3.3-70b-versatile"}`

## POST /brands → 201

```bash
curl -X POST http://localhost:8000/brands -H "Content-Type: application/json" \
  -d '{"name": "Fitness Brand", "description": "Strength training studio"}'
```
`name` 1–100 chars (required), `description` up to 500 chars (optional).

```json
{
  "id": "3f2b6c1e-...", "name": "Fitness Brand", "description": "Strength training studio",
  "state": {"name_suggestions": [], "selected_name": null, "tagline": null, "alternate_taglines": [],
            "target_audience": null, "tone": null, "positioning": null, "keywords": [],
            "constraints": [], "version": 0},
  "message_count": 0, "created_at": "2026-12-01T10:00:00Z", "updated_at": "2026-12-01T10:00:00Z"
}
```

## GET /brands → 200

Newest activity first.

```json
[{"id": "3f2b...", "name": "Fitness Brand", "selected_name": "Apex Form",
  "updated_at": "2026-12-01T10:05:00Z", "message_count": 4}]
```

## GET /brands/{id} → 200

Same shape as the create response.

## GET /brands/{id}/context → 200

Query: `limit` (1–200, default `MAX_RECENT_MESSAGES`) = how many recent messages to return.

```json
{
  "brand_id": "3f2b...", "name": "Fitness Brand", "description": null,
  "state": {"...": "..."}, "summary": "", "message_count": 4,
  "recent_messages": [
    {"id": 1, "role": "user", "content": "I want a fitness brand", "created_at": "..."},
    {"id": 2, "role": "assistant", "content": "Here is a first direction...", "created_at": "..."}
  ]
}
```

## DELETE /brands/{id} → 204

Deletes the brand and all its messages (cascade). Other brands are untouched.

## POST /chat → 200

```bash
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"brand_id": "3f2b6c1e-...", "message": "Make it more premium"}'
```
`message`: 1–2000 chars after trimming.

```json
{
  "response": "I moved the brand up-market: ...",
  "brand_id": "3f2b6c1e-...",
  "state": {"selected_name": "Apex Form", "tagline": "Strength, refined.", "version": 2, "...": "..."}
}
```

`response` is the assistant reply (markdown). `state` is the full brand state after this turn.
