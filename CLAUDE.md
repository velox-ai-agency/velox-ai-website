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
