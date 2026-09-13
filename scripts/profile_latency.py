"""Where does the reply latency actually go?

The reply path is measured end to end at 27-47s, which is unsellable for a
WhatsApp bot. The fix is not obvious from the number alone, because two very
different shapes produce it:

* **A slow first token.** The model thinks before it emits anything. Every
  second is dead air and the only fixes are a faster model or not waiting.
* **A long generation.** The first token arrives quickly and the model then
  types 700 tokens. Perceived latency can be fixed by streaming, which costs
  nothing but changes what the customer sees.

A reasoning model can be both, and a generous ``LLM_MAX_TOKENS`` makes the
second invisible in the config. So this measures, per chain entry: wall time,
time to first byte, time to first *content*, and the prompt/completion token
split that says how much of the generation was trace rather than answer.

This calls paid providers.

    .venv/bin/python scripts/profile_latency.py
    .venv/bin/python scripts/profile_latency.py --model nvidia:moonshotai/kimi-k3
    .venv/bin/python scripts/profile_latency.py --stream-only
"""

import argparse
import asyncio
import json
import os
import pathlib
import sys
import time
from typing import Any

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        os.execv(
            str(VENV_PY),
            [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]],
        )

# A realistic customer turn: short, Egyptian colloquial, answerable from the
# knowledge base. The reply length this provokes is typical for the product.
QUESTION = "عندكم توصيل للإسكندرية؟ والتوصيل بياخد كام يوم؟"

# Injected the way build_knowledge_block renders it, so the prompt is the size a
# real reply sends. Length matters: it sets the prompt tokens the provider bills
# and the prefill the model does before it can start writing.
KNOWLEDGE = """

### معلومات موثوقة عن النشاط التجاري
استخدم هذه المعلومات للإجابة على سؤال العميل. لا تخترع أي تفاصيل غير مذكورة هنا (الأسعار، المدة، الشروط).
- (التوصيل والشحن) التوصيل متاح لجميع محافظات مصر. تكلفة التوصيل داخل القاهرة والجيزة 35 جنيه لأي أوردر، وخارج القاهرة 60 جنيه. التوصيل للإسكندرية متاح خلال 3 أيام عمل. الأوردرات اللي بتتطلب قبل الساعة 2 الظهر بتتشاف في نفس اليوم.
- (مواعيد العمل) مواعيد العمل من السبت للخميس، من 10 الصباح لحد 10 بالليل. الجمعة إجازة. خدمة العملاء متاحة على الواتساب في نفس المواعيد."""


def _ok(message: str) -> None:
    print(message)


async def _prompt(tenant_id: Any) -> list[dict[str, str]]:
    """The exact message list a real reply sends, from the real prompt engine."""
    from app.core.database import async_session_factory
    from app.models.message import Message
    from app.services.prompts import resolve_system_prompt

    async with async_session_factory() as session:
        from app.models.tenant import Tenant

        tenant = await session.get(Tenant, tenant_id)
        system_prompt = await resolve_system_prompt(session, tenant)

    print(f"system prompt: {len(system_prompt)} chars, knowledge: {len(KNOWLEDGE)} chars")
    del Message
    return [
        {"role": "system", "content": system_prompt + KNOWLEDGE},
        {"role": "user", "content": QUESTION},
    ]


async def _retrieval_cost(tenant_id: Any) -> None:
    """Time the embedding round trip that precedes every model call."""
    from app.core.database import async_session_factory
    from app.services.rag import search

    timings = []
    for _ in range(3):
        started = time.perf_counter()
        async with async_session_factory() as session:
            await search(session, tenant_id, QUESTION)
        timings.append(time.perf_counter() - started)
    print(
        f"retrieval (embed + pgvector): {min(timings):.2f}-{max(timings):.2f}s "
        f"over {len(timings)} calls"
    )


async def _time_entry(entry: Any, messages: list[dict[str, str]], runs: int) -> None:
    """Time one model end to end, including its token split."""
    from app.services.llm import chat_completion

    for run in range(1, runs + 1):
        started = time.perf_counter()
        try:
            result = await chat_completion(messages, models=[entry.label])
        except Exception as exc:  # noqa: BLE001 — a failure is a result here
            print(f"  {entry.label} run {run}: FAILED after "
                  f"{time.perf_counter() - started:.1f}s — {str(exc)[:100]}")
            continue
        elapsed = time.perf_counter() - started
        completion = result.completion_tokens or 0
        rate = f"{completion / elapsed:.1f} tok/s" if elapsed else "n/a"
        print(
            f"  {entry.label} run {run}: {elapsed:5.1f}s  "
            f"prompt={result.prompt_tokens} completion={completion}  "
            f"answer={len(result.text)} chars  {rate}"
        )
        print(f"      {result.text[:90]}")


async def _stream_entry(entry: Any, messages: list[dict[str, str]], runs: int) -> None:
    """Time first byte and first *content*, streaming.

    The distinction is the whole point. A reasoning model that streams its trace
    gives a fast first byte and a slow first answer, so streaming would show the
    customer a thinking indicator rather than a reply — and the fix has to be the
    model, not the transport.
    """
    import httpx

    for run in range(1, runs + 1):
        started = time.perf_counter()
        first_any: float | None = None
        first_content: float | None = None
        reasoning_chars = 0
        content_chars = 0
        finish: str | None = None

        async with httpx.AsyncClient(timeout=180) as client:
            async with client.stream(
                "POST",
                f"{entry.provider.base_url.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {entry.provider.api_key}",
                    "Content-Type": "application/json",
                    **entry.provider.extra_headers,
                },
                json={
                    "model": entry.model,
                    "messages": messages,
                    "temperature": 0.3,
                    "max_tokens": 1200,
                    "stream": True,
                },
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    print(f"  {entry.label} run {run}: HTTP {response.status_code} "
                          f"{body[:120]!r}")
                    continue
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    # Some providers stream the trace in a separate field; count
                    # it so the split between thinking and answering is visible.
                    trace = delta.get("reasoning_content") or delta.get("reasoning")
                    if trace:
                        reasoning_chars += len(trace)
                        if first_any is None:
                            first_any = time.perf_counter() - started
                    text = delta.get("content")
                    if text:
                        content_chars += len(text)
                        if first_content is None:
                            first_content = time.perf_counter() - started
                            if first_any is None:
                                first_any = first_content
                    if choices[0].get("finish_reason"):
                        finish = choices[0]["finish_reason"]

        total = time.perf_counter() - started
        first_any_text = f"{first_any:.1f}s" if first_any is not None else "never"
        first_content_text = (
            f"{first_content:.1f}s" if first_content is not None else "never"
        )
        print(
            f"  {entry.label} run {run}: total {total:5.1f}s  "
            f"first-byte {first_any_text}  first-content {first_content_text}"
        )
        print(
            f"      trace {reasoning_chars} chars, answer {content_chars} chars, "
            f"finish={finish}"
        )


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="append", help="Chain entry; repeatable")
    parser.add_argument("--runs", type=int, default=2, help="Timed runs per model")
    parser.add_argument(
        "--stream-only", action="store_true", help="Skip the non-streaming pass"
    )
    args = parser.parse_args()

    from app.core.config import settings
    from app.core.database import async_session_factory, init_db
    from app.services.llm import resolve_chain
    from app.services.tenants import get_or_create_default_tenant

    await init_db()
    async with async_session_factory() as session:
        tenant = await get_or_create_default_tenant(session)
        await session.commit()
        tenant_id = tenant.id

    print(f"chain: {', '.join(settings.llm_models)}")
    print(f"max_tokens: {settings.llm_max_tokens}  temperature: {settings.llm_temperature}")
    print(f"history limit: {settings.conversation_history_limit} messages\n")

    messages = await _prompt(tenant_id)
    await _retrieval_cost(tenant_id)

    if args.model:
        chain = [e for e in resolve_chain() if e.label in args.model]
        unknown = set(args.model) - {e.label for e in chain}
        if unknown:
            print(f"not in the configured chain: {', '.join(sorted(unknown))}")
            return 1
    else:
        chain = resolve_chain()

    if not args.stream_only:
        print("\n--- non-streaming (what the reply path does today) ---")
        for entry in chain:
            await _time_entry(entry, messages, args.runs)

    print("\n--- streaming (would the customer see text sooner?) ---")
    for entry in chain:
        await _stream_entry(entry, messages, args.runs)

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
