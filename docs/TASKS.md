# Tasks

## Phase 1: brain folder
- [x] PRD, DESIGN, TECH_STACK, TASKS, ARCHITECTURE, DATABASE_SCHEMA, API_DOCUMENTATION, USER_FLOWS, ACCEPTANCE_CRITERIA
- [x] CLAUDE.md, .env.example

## Phase 2: build
- [ ] Config, DB engine/session, models (Brand, Message)
- [ ] Brand CRUD service + routes (create, list, get, context, delete)
- [ ] Context builder + prompts
- [ ] LLM client (Groq wrapper behind a protocol)
- [ ] Chat service (validate, retry, fallback, merge, one transaction)
- [ ] Rolling summariser
- [ ] Static UI (dropdown, new brand, chat, brand sheet, loading/error/empty states, mobile)
- [ ] Tests (brands, chat, isolation, context builder)
- [ ] Postman collection + scripts/demo.sh

## Phase 3: docs and quality
- [ ] README with all required sections
- [ ] ruff check + format clean
- [ ] All tests pass
- [ ] Run demo.sh against the real Groq API and paste real responses into the README

## Phase 4: ship
- [ ] Public GitHub repo `ai-brand-assistant`
- [ ] Neon project + pooled connection string
- [ ] Vercel deploy with env vars
- [ ] Hugging Face Docker Space (backup)
- [ ] Verify both live URLs (health, 2 brands, switch, reload, no leakage)
- [ ] Live links in README

## Phase 5: extras
- [ ] Promo video in /media
- [ ] Loom walkthrough (owner records)
