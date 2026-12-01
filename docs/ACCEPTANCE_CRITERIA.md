# Acceptance criteria

Each item names how it is verified: **T** = automated test, **M** = manual check on the live app.

## Brands
- [x] `POST /brands {"name": "Fitness Brand"}` returns 201 with a UUID `id` and an empty state (version 0). **T** `test_brands.py`
- [x] Missing/blank name returns 422 in the standard error shape. **T**
- [x] `GET /brands` lists id, name, selected_name, updated_at, message_count. **T**
- [x] `GET /brands/{unknown}` returns 404 `brand_not_found`. **T**
- [x] `DELETE /brands/{id}` returns 204 and removes its messages. **T**

## Chat
- [x] `POST /chat` returns `{"response", "brand_id", "state"}` with `response` top-level. **T** `test_chat.py`
- [x] A user and an assistant message are saved, state version increments, in one transaction. **T**
- [x] Empty message or >2000 chars returns 422. Unknown brand returns 404. **T**
- [x] Invalid LLM JSON triggers exactly one repair retry. **T**
- [x] Two invalid outputs: reply saved, state unchanged, still 200. **T**
- [x] Groq rate limit returns 503 `llm_rate_limited`; timeout returns 502 `llm_unavailable`; no traceback; nothing saved. **T**

## Context
- [x] The prompt contains the system rules, the CURRENT BRAND STATE, the CONVERSATION SUMMARY, recent turns, then the new message, in that order. **T** `test_context_builder.py`
- [x] Only the last N (`MAX_RECENT_MESSAGES`) unsummarised messages are sent. **T**
- [x] When unsummarised messages exceed N, one summarisation call folds the older ones into the summary. **T**
- [x] "Make it more premium" after "I want a fitness brand" returns an updated tagline/audience that keeps fitness. **M** (real Groq run, pasted in README)

## Isolation (automatic fail if broken)
- [x] With brands A ("fitness, premium") and B ("kids toys"), the messages sent to the LLM for B contain no text from A. **T** `test_isolation.py`
- [x] Deleting A leaves B's brand, state and messages untouched. **T**
- [x] Every DB query in the services filters by `brand_id`; no module-level conversation state. **Code review**
- [ ] On the live app: switch A → B → A and reload; each brand shows only its own history. **M**

## Delivery
- [x] `ruff check` and `ruff format --check` clean; all tests pass. **T**
- [x] Vercel URL live and verified (https://aibrandassistantms.vercel.app/). **M**
