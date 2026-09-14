# Velox-AI: Multi-Tenant AI WhatsApp/Telegram SaaS Backend

## Project Overview
Building an async Multi-Tenant AI SaaS backend targeting SMEs in Egypt and the Gulf. Python 3.11+, FastAPI, PostgreSQL 16 + pgvector, Redis 7, ARQ task queue, OpenRouter API.

## Core Architecture Rules
1. **Non-Blocking Webhooks**: FastAPI webhook endpoints MUST return HTTP 200 OK within 50ms. NEVER call LLM synchronously.
2. **Message Debouncing**: Buffer incoming messages in Redis for 2.5s per user session to bundle rapid fragmented messages.
3. **Clean Separation**:
   - `app/api/` — routers & webhooks
   - `app/core/` — config, security, redis, database
   - `app/models/` — SQLAlchemy models & pgvector schema
   - `app/schemas/` — Pydantic v2 schemas
   - `app/services/` — OpenRouter client, Groq client, prompt engine
   - `app/workers/` — ARQ background tasks

## AI Engine
- **OpenRouter API** with fallback chain: DeepSeek V4 Flash → Gemini Flash → Claude
- **Audio/STT**: Groq API (Whisper Large v3 for Arabic voice notes)
- **Embeddings dimension**: 1536 (OpenAI text-embedding-3-small)

## Messaging Channels
1. Telegram Bot API (quick local demos)
2. Evolution API (QR code WhatsApp testing)
3. Meta Cloud API (production)

## Multi-Tenancy
Row-level `tenant_id` filtering across all tables.

## Code Standards
- Type hints on all public functions
- Docstrings in Google style
- 4-space indentation for Python
- No wildcard imports
- Use async/await everywhere
- Pydantic v2 for all schemas
- SQLAlchemy 2.0 async patterns

## Velox Product & Demo Standards (from Hisham, 2026-09-14 — MANDATORY)

### Two-layer model
- Cloudflare demos = the SHOWCASE layer the client browses.
- The REAL PRODUCT = the wired system: web chat + WhatsApp + Telegram + admin panel, ALL connected to this backend — demonstrated LIVE in client meetings as "the final product".

### Every client demo delivers 4 working pieces
1. Web chat widget connected to the REAL brain (this backend tenant chat API) — real AI replies. A scripted chat is allowed ONLY as an instant-offline fallback, clearly labeled, never as the only mode.
2. WhatsApp CTA (wa.me) — same brain via Evolution API.
3. Telegram CTA (t.me) — same brain via the Telegram channel.
4. Admin panel — real page wired to the API: recent conversations, knowledge files, add/edit knowledge.

### Tenants
- Demo tenants in the knowledge DB: demo-clinic, demo-coffee, demo-oud.
- Every demo site maps to exactly one tenant id; the widget sends it with every message.

### Quality bar
- Arabic-first RTL UI, Egyptian dialect replies, optional English toggle.
- Reference design: https://velox-re-template.pages.dev
- No firewall/port exposure changes without explicit approval from Hisham.

### Deploy
- Wrangler is pre-authenticated on this server — do NOT run wrangler login.
- Deploy: PATH=$HOME/.hermes/node/bin:$PATH npx -y wrangler@latest pages deploy <dir> --project-name=<name>
- Commit the demo source after every successful deploy.
