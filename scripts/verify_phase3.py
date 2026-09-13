"""Phase 3 verification — the AI reply engine, end to end against the live stack.

Runs the real Postgres, Redis, and Evolution API containers; the pipeline step
stubs the language model so it does not depend on a provider being up. Set an
``*_API_KEY`` in ``.env`` to also exercise the real fallback chain, which is
validated entry by entry against each provider's own model catalogue.

    .venv/bin/python scripts/verify_phase3.py
"""

import asyncio
import os
import pathlib
import sys
from typing import Any

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        os.execv(str(VENV_PY), [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]])

# The Evolution API key the compose file configures, so delivery is really attempted.
EVOLUTION_API_KEY = "velox_evolution_key_123"
EVOLUTION_INSTANCE = "velox_instance"
TEST_PEER = "555000999"
DEBOUNCE_WAIT = 3.5
FAKE_REPLY = "أهلاً بيك! تحت أمرك في أي وقت."

failures: list[str] = []


def _ok(message: str) -> None:
    print(f"[OK]   {message}")


def _fail(message: str) -> None:
    print(f"[FAIL] {message}")
    failures.append(message)


def _skip(message: str) -> None:
    print(f"[SKIP] {message}")


async def _purge(session_factory: Any, redis: Any, tenant_id: Any) -> None:
    """Remove this script's leftovers so a re-run starts clean."""
    from sqlalchemy import delete

    from app.models.conversation import Conversation
    from app.models.message import Message

    async for key in redis.scan_iter(match=f"deb:*:{tenant_id}:*"):
        await redis.delete(key)
    await redis.delete("velox_default")
    async with session_factory() as session:
        await session.execute(delete(Message).where(Message.tenant_id == tenant_id))
        await session.execute(delete(Conversation).where(Conversation.tenant_id == tenant_id))
        await session.commit()


async def main() -> int:
    from uuid import UUID

    import httpx
    from arq.worker import Worker
    from sqlalchemy import select

    from app.core.arq import close_arq_pool
    from app.core.config import settings
    from app.core.database import async_session_factory, close_db, init_db
    from app.core.redis import close_redis, get_redis
    from app.main import app
    from app.models.conversation import Conversation
    from app.models.message import Message
    from app.models.tenant import Tenant
    from app.services.llm import (
        CompletionResult,
        LLMError,
        chat_completion,
        resolve_chain,
    )
    from app.services.prompts import resolve_system_prompt
    from app.services.tenants import get_or_create_default_tenant
    from app.workers.tasks import WorkerSettings

    # Delivery must reach the real Evolution container.
    settings.evolution_api_url = "http://localhost:8080"
    settings.evolution_api_key = EVOLUTION_API_KEY
    settings.evolution_instance_name = EVOLUTION_INSTANCE

    print("=== Phase 3 verification: AI reply engine ===\n")

    # ---------------------------------------------------------------- step 1
    print("1. Schema and tenant")
    await init_db()
    async with async_session_factory() as session:
        tenant = await get_or_create_default_tenant(session)
        await session.commit()
        tenant_id: UUID = tenant.id
    _ok(f"Tenant ready: slug={tenant.slug} dialect={tenant.dialect} id={tenant_id}")

    redis = await get_redis()
    await _purge(async_session_factory, redis, tenant_id)

    # ---------------------------------------------------------------- step 2
    print("\n2. Prompt engine")
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_id)
        prompt = await resolve_system_prompt(session, tenant)

    if "حضرتك" in prompt:
        _ok("Egyptian dialect guidelines present in the system prompt")
    else:
        _fail("System prompt is missing Egyptian dialect guidelines")
    if tenant.name in prompt:
        _ok(f"Business name interpolated: {tenant.name!r}")
    else:
        _fail("Business name was not interpolated into the system prompt")
    first_line = prompt.strip().splitlines()[0]
    print(f"       > {first_line}")

    # ---------------------------------------------------------------- step 3
    print("\n3. LLM fallback chain")

    chain = resolve_chain()
    print(f"       {len(chain)} entries: {', '.join(e.label for e in chain)}")

    for name in dict.fromkeys(entry.provider.name for entry in chain):
        provider = next(e.provider for e in chain if e.provider.name == name)
        if provider.configured:
            _ok(f"Provider {name!r} is configured")
        else:
            _fail(
                f"Provider {name!r} has no API key — every {name} entry in the chain "
                f"will fail. Set {name.upper()}_API_KEY in .env."
            )

    # A configured id that does not exist fails on every single message, and the
    # fallback chain hides it by answering with the next model. Validating each
    # entry against its own provider's catalogue is the only way to notice.
    catalogues: dict[str, set[str] | None] = {}
    async with httpx.AsyncClient(timeout=30.0) as client:
        for entry in chain:
            name = entry.provider.name
            if name in catalogues:
                continue
            url = f"{entry.provider.base_url.rstrip('/')}/models"
            try:
                response = await client.get(url)
            except httpx.HTTPError as exc:
                _fail(f"Could not reach {name}'s catalogue at {url}: {exc}")
                catalogues[name] = None
                continue
            if response.status_code != 200:
                _fail(f"Could not fetch {name}'s model catalogue (HTTP {response.status_code})")
                catalogues[name] = None
                continue
            catalogues[name] = {m["id"] for m in response.json()["data"]}

    for entry in chain:
        known = catalogues.get(entry.provider.name)
        if known is None:
            continue
        if entry.model in known:
            _ok(f"Model exists: {entry.label}")
        else:
            _fail(
                f"Model {entry.label!r} is not in {entry.provider.name}'s catalogue of "
                f"{len(known)} — every message burns a round-trip on it before falling through"
            )

    if not any(entry.provider.configured for entry in chain):
        _skip("No provider has an API key — live model call skipped")
    else:
        try:
            result = await chat_completion(
                # A reasoning model spends tokens on its trace before its answer,
                # so a 10-token probe returns a valid 200 with null content and
                # reports a false failure. 64 leaves room for a short trace plus
                # the answer while still keeping the check cheap.
                [{"role": "user", "content": "قول 'تمام' وبس"}],
                max_tokens=64,
            )
            _ok(f"Live completion from {result.model}: {result.text[:60]!r}")
            for failure in result.failures:
                print(f"       fell through: {failure.label} -> {failure.reason[:110]}")
        except LLMError as exc:
            _fail(f"No model answered: {str(exc)[:220]}")
            reasons = " ".join(f.reason for f in exc.failures)
            if "402" in reasons:
                print(
                    "       HTTP 402 means the OpenRouter account has no credits: the key\n"
                    "       authenticates, but generation is blocked. Top up at\n"
                    "       https://openrouter.ai/settings/credits and re-run."
                )
            if "401" in reasons or "403" in reasons:
                print(
                    "       HTTP 401/403 means a key was rejected and is probably revoked.\n"
                    "       Check the *_API_KEY values in .env."
                )

    # ---------------------------------------------------------------- step 4
    print("\n4. Full pipeline (webhook -> debounce -> worker -> model -> channel)")

    async def _stub_completion(messages: list[dict[str, str]], **kwargs: Any) -> CompletionResult:
        """Stand in for the model so the pipeline can be verified without a key."""
        assert messages[0]["role"] == "system", "system prompt must come first"
        print(f"       model saw {len(messages)} message(s); system prompt {len(messages[0]['content'])} chars")
        return CompletionResult(text=FAKE_REPLY, model="stub/verify", completion_tokens=12)

    import app.services.replies as replies_module

    original = replies_module.chat_completion
    replies_module.chat_completion = _stub_completion

    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://verify") as client:
            payload = {
                "event": "messages.upsert",
                "instance": EVOLUTION_INSTANCE,
                "data": {
                    "key": {
                        "remoteJid": f"{TEST_PEER}@s.whatsapp.net",
                        "fromMe": False,
                        "id": "VERIFY1",
                    },
                    "pushName": "Verifier",
                    "message": {"conversation": "عندكم عرض على الباقة؟"},
                    "messageType": "conversation",
                },
            }
            response = await client.post("/webhook/evolution", json=payload)
            if response.status_code == 200:
                _ok(f"Webhook answered {response.status_code}")
            else:
                _fail(f"Webhook answered {response.status_code}, expected 200")

        buffered = await redis.llen(f"deb:msgs:{tenant_id}:evolution:{TEST_PEER}@s.whatsapp.net")
        if buffered == 1:
            _ok("Inbound message buffered in Redis for debouncing")
        else:
            _fail(f"Expected 1 buffered message, found {buffered}")

        print(f"       waiting {DEBOUNCE_WAIT}s for the debounce window to close...")
        await asyncio.sleep(DEBOUNCE_WAIT)

        worker = Worker(
            functions=WorkerSettings.functions,
            redis_settings=WorkerSettings.redis_settings,
            queue_name=WorkerSettings.queue_name,
            burst=True,
            poll_delay=0.5,
        )
        await worker.async_run()
        _ok("ARQ worker drained the queue")

        async with async_session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(Message)
                        .where(Message.tenant_id == tenant_id)
                        .order_by(Message.created_at)
                    )
                )
                .scalars()
                .all()
            )
            conversations = (
                (
                    await session.execute(
                        select(Conversation).where(Conversation.tenant_id == tenant_id)
                    )
                )
                .scalars()
                .all()
            )
    finally:
        replies_module.chat_completion = original

    roles = [row.role for row in rows]
    if roles == ["user", "assistant"]:
        _ok(f"Persisted one user turn and one assistant turn: {roles}")
    else:
        _fail(f"Expected ['user', 'assistant'] in messages, found {roles}")

    if rows and rows[0].content == "عندكم عرض على الباقة؟":
        _ok("The user's text round-tripped intact")
    if len(rows) > 1 and rows[1].content == FAKE_REPLY:
        _ok(f"Assistant reply stored: {rows[1].content!r} ({rows[1].tokens_used} tokens)")
    if conversations:
        _ok(f"Conversation reused/created: {conversations[0].id}")

    # ---------------------------------------------------------------- step 5
    print("\n5. Outbound delivery to the live Evolution API")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{settings.evolution_api_url}/message/sendText/{EVOLUTION_INSTANCE}",
                headers={"apikey": EVOLUTION_API_KEY},
                json={"number": TEST_PEER, "text": "probe"},
            )
        if response.status_code < 500:
            _ok(
                f"Evolution API reachable at {settings.evolution_api_url} "
                f"(HTTP {response.status_code})"
            )
            print(f"       body: {response.text[:160]}")
            if response.status_code == 404:
                print(
                    "       A 404 is expected until a WhatsApp instance is connected:\n"
                    "       the outbound path is wired, but there is no number to send from."
                )
        else:
            _fail(f"Evolution API returned HTTP {response.status_code}")
    except httpx.HTTPError as exc:
        _fail(f"Evolution API unreachable at {settings.evolution_api_url}: {exc}")

    # ---------------------------------------------------------------- teardown
    await close_arq_pool()
    await close_redis()
    await close_db()

    print("\n=== Phase 3 verification complete ===")
    if failures:
        print(f"\n{len(failures)} check(s) failed:")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("All checks passed.")
    print(
        "\nNote: delivery was attempted but not delivered — the Evolution instance\n"
        "has no WhatsApp number connected yet, which is a Phase 4 concern."
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
