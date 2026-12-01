# Tasks

## Phase 1: brain folder
- [x] PRD, DESIGN, TECH_STACK, TASKS, ARCHITECTURE, DATABASE_SCHEMA, API_DOCUMENTATION, USER_FLOWS, ACCEPTANCE_CRITERIA
- [x] CLAUDE.md, .env.example

## Phase 2: build
- [x] Config, DB engine/session, models (Brand, Message)
- [x] Brand CRUD service + routes (create, list, get, context, delete)
- [x] Context builder + prompts
- [x] LLM client (Groq wrapper behind a protocol)
- [x] Chat service (validate, retry, fallback, merge, one transaction)
- [x] Rolling summariser
- [x] Static UI (dropdown, new brand, chat, brand sheet, loading/error/empty states, mobile)
- [x] Tests (brands, chat, isolation, context builder)
- [x] Postman collection + scripts/demo.sh

## Phase 3: docs and quality
- [x] README with all required sections
- [x] ruff check + format clean
- [x] All tests pass
- [x] Run demo.sh against the real Groq API and paste real responses into the README

## Phase 4: ship
- [x] Public GitHub repo `ai-brand-assistant`
- [x] Neon project + pooled connection string
- [x] Vercel deploy with env vars
- [x] Verify the live URL (health, 2 brands, chat, switch, context, delete, no leakage)
- [x] Live link in README

## Phase 5: extras
- [x] Promo, walkthrough and scaling videos in videos/
- [x] Video walkthrough published: https://youtu.be/iWRPW5fnXOg
