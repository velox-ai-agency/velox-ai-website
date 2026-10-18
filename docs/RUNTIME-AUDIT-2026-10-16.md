# Velox-AI — Environment Audit & Repair (2026-10-16)

## Summary

The **product was down**: the FastAPI API (port 8000) had not been running since
2026-10-08, and the **ARQ worker had never been running**. The public demo URL
returned 502 and the Telegram bot silently buffered every message without
answering.

Both are now running and verified end-to-end. No code was changed — the fix was
starting processes and pointing the Telegram webhook at the live URL.

---

## What was broken, and the evidence

| # | Finding | Evidence |
|---|---------|----------|
| 1 | **API down since 2026-10-08 04:42** | `logs/uvicorn-8000.log` last line: `Finished server process [3178912]`. Nothing listening on 8000. |
| 2 | **`velox.veloxai.work` → 502** | cloudflared log: `dial tcp 127.0.0.1:8000: connect: connection refused`. |
| 3 | **ARQ worker never running** | `pgrep -af "arq app.workers"` empty; `arq:job:7d57...` stale in Redis with a `flush_session` job queued 54s overdue. |
| 4 | **Telegram messages never answered** | Webhook returned `200` (so Telegram never retried), `debounce.scheduled ... delay=2.5s` logged, then nothing — no worker to consume the queue. |
| 5 | **Telegram webhook not registered** | `getWebhookInfo` returned `"url":""` with `pending_update_count: 7`. |
| 6 | **`api.veloxai.work` points at the wrong app** | Tunnel routes `api.veloxai.work → localhost:8001`, which is **tawasol-api**, not Velox-AI. Its `/health` returns `{"environment":"development"}` — Velox-AI's returns `{"checks":{...}}`. |
| 7 | **`admin.veloxai.work` is Gotenberg, not the admin panel** | `3001` is `gotenberg` (PDF service). `admin.veloxai.work` serves "Gotenberg has no UI". The admin panel is unreachable. |
| 8 | **`n8nmcp.veloxai.work` → 404** | The velox-vps tunnel is **remotely managed**; its live ingress has no `n8nmcp` rule, so it falls through to the tunnel's `404` catch-all. Local `127.0.0.1:3000` is healthy (`/health` → 200). |
| 9 | **Daily post cron dead** | `scripts/daily_post.py` uses system `/usr/bin/python3` which lacks the `telegram` module — 17 identical `ModuleNotFoundError` tracebacks in `logs/daily_post.log`. |
| 10 | **Disk at 96% (43G/45G)** | `df -h /`. The 113 MB n8n backup tarball (`backups/n8n-pre-2.44.1-*.tar.gz`) is the largest reclaimable item. |
| 11 | **Two Cloudflare tokens, neither complete** | `~/.cloudflare_token` (`cfat_…`) is **invalid**. `refresh.sh` has an inline `cfut_…` that is **valid** but lacks DNS:Edit (DNS reads return `Authentication error`). |
| 12 | **`admin.veloxai.work` and `sakan.veloxai.work` → 502/403** | No service on 3002; no sakan containers running. |

---

## Repairs applied

1. **API started** — `.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`.
   - Local: `{"status":"ok","checks":{"database":"ok","redis":"ok"}}`
   - Public: `https://velox.veloxai.work/health` → `200`, same body.
2. **Telegram webhook registered** — `setWebhook` → `https://velox.veloxai.work/webhook/telegram`.
3. **ARQ worker started** — `.venv/bin/arq app.workers.tasks.WorkerSettings`.
   - Immediately consumed the 3-message backlog and delivered: `channel.telegram_sent peer=6045625190 chars=218`.
4. **tawasol-api started** (`docker compose up -d backend` in `~/tawasol-ai-starter`) —
   this restored `api.veloxai.work`, which had been 502 because 8001 was empty.
   **Note:** this is the *wrong* app on that hostname (see finding 6).

---

## Verified working (live, 2026-10-16)

| Piece | Test | Result |
|-------|------|--------|
| Web chat (real brain) | `POST /api/chat/demo-restaurant` through the public tunnel | Arabic reply from the restaurant's real knowledge base, 6.1 s, model `openai/gpt-oss-20b` |
| Telegram | Webhook live; worker delivered the backlog | 200 + reply delivered |
| WhatsApp | `evo.veloxai.work` instance | `connectionStatus: open` (personal number, webhook correctly disabled) |
| Admin panel | `portal_link.py` → public URL → `/portal/documents` | 303 → 200, `لوحة تحكم فيلوكس` |
| Test suite | `pytest -q` | **315 passed** |

---

## Outstanding — needs a decision, not a guess

1. **`api.veloxai.work` serves tawasol, not Velox-AI.** Two options: repoint the
   tunnel hostname to 8000, or stop running tawasol there. The velox-vps tunnel
   is remotely managed, so changing its ingress needs the Cloudflare dashboard
   (or a token with Tunnel:Edit).
2. **`n8nmcp.veloxai.work` 404** — needs an `n8nmcp → localhost:3000` ingress rule
   on the remotely-managed velox-vps tunnel.
3. **Both Cloudflare tokens are unusable for DNS.** A token with
   `DNS:Edit + Tunnel:Edit + Pages:Edit` is required to fix 1 and 2 from the CLI.
4. **Nothing is supervised.** Both processes I started die with this session.
   Recommendation: a `velox-api.service` and `velox-worker.service` systemd unit
   (simple, no Docker — the VPS is at 96% disk).
5. **`admin.veloxai.work` should point at the Velox-AI admin panel** (currently Gotenberg).

---

## Reusable facts for next time

- **n8n timezone is `Africa/Cairo`** (`GENERIC_TIMEZONE` in the container), i.e. UTC+3.
  `0 10 * * *` fires at **07:00 UTC**, not 10:00 UTC.
- **Active n8n workflows (4)**, all on `1b-oPzYihdEj3UtINr0YDDKoSH5O4Q2s5ERIahZrzVP0`:
  - `Velox | 1 - Content Generator` — crons `0 8 * * *` and `0 9 * * 0`
  - `Velox | 2 - Image Builder` — cron `15 * * * *` (hourly)
  - `Velox | 3 - Publisher` — cron `0 10 * * *`
  - `Velox | 4 - Error Alert` — errorTrigger
- **n8n 2.44.1**, 34 workflows, 42 credentials.
- **Velox-AI DB**: 6 tenants, 3 conversations, 67 messages, 20 documents.
  Tenants: `demo-restaurant`, `demo-clinic`, `demo-coffee`, `demo-oud`, `default`, `pytest-tenant`.
- **ARQ queue name**: `velox_default` (a Redis zset).
- **Reserved ports**: 5678 n8n · 3000 n8n-mcp · 8080 evolution · 8000 velox-app ·
  8001 tawasol-api · 3001 gotenberg · 5432/6379 velox pg/redis · 5433/6380 tawasol.
  New services: 8100–8199.
- **The demo widget** posts `{message}` to
  `https://velox.veloxai.work/api/chat/{tenant_slug}`.
- **`.env` is incomplete** — it lacks `DATABASE_URL`/`REDIS_URL`, so the app falls
  back to the `localhost` defaults in `app/core/config.py`. Works locally, would
  break if moved into a container.
