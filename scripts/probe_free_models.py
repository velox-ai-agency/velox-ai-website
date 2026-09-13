"""Hunt for free models that are fast enough to answer a WhatsApp message.

The reply path takes 27-47s before the customer sees anything, and
``scripts/profile_latency.py`` shows why: 31.6s of a 34.1s reply is spent before
the first byte, and a trivial "قول أهلاً" costs the same 35.7s as a full prompt.
Prompt size is irrelevant, so this is queueing on a free tier, not prefill and
not generation. Streaming cannot help and neither can a smaller max_tokens —
only a different model can.

The constraint is that the model must be free. So this measures the free
catalogue instead of guessing from model names: time to first *content* token on
a prompt small enough that the number is pure queue, then the same figures on a
real Egyptian-Arabic reply so the candidates can be read rather than scored.

A model that 429s is a result, not an error: a free tier that rate-limits hard
is unusable for a bot answering every customer message.

    .venv/bin/python scripts/probe_free_models.py
    .venv/bin/python scripts/probe_free_models.py --arabic
    .venv/bin/python scripts/probe_free_models.py --arabic --model google/gemma-4-26b-a4b-it:free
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

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"

# Trivial enough that the time to answer it is the provider's queue, not the
# model's work. max_tokens is deliberately tiny for the same reason.
PROBE_PROMPT = "قول أهلاً"
PROBE_MAX_TOKENS = 8

# The real test: a customer turn answerable from the knowledge base, in Egyptian
# colloquial. Scored on latency, read on quality — a fast model that answers in
# Modern Standard Arabic is not usable for this product.
ARABIC_SYSTEM = (
    "إنت مساعد خدمة عملاء لنشاط تجاري في مصر. بتتكلم بالعامية المصرية بس، "
    "بأسلوب ودود ومختصر. متخترعش أي تفاصيل."
)
ARABIC_QUESTION = "عندكم توصيل للإسكندرية؟ والتوصيل بياخد كام يوم؟"
ARABIC_KNOWLEDGE = (
    "\n\n### معلومات موثوقة عن النشاط التجاري\n"
    "- (التوصيل والشحن) التوصيل متاح لجميع محافظات مصر. تكلفة التوصيل داخل "
    "القاهرة والجيزة 35 جنيه لأي أوردر، وخارج القاهرة 60 جنيه. التوصيل "
    "للإسكندرية متاح خلال 3 أيام عمل."
)
ARABIC_MAX_TOKENS = 300

# Not chat models: music generation and a content classifier. They answer the
# catalogue filter but cannot reply to a customer.
_NOT_CHAT = ("lyria", "content-safety", "embed", "whisper", "tts")


def _is_free(model: dict[str, Any]) -> bool:
    """Whether both prompt and completion are priced at exactly zero."""
    pricing = model.get("pricing") or {}
    return all(
        str(pricing.get(key)) in ("0", "0.0", "0.00", "0.000000")
        for key in ("prompt", "completion")
    )


async def list_free_models() -> list[str]:
    """Every free, chat-capable model id in OpenRouter's catalogue."""
    import httpx

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(OPENROUTER_MODELS_URL)
    response.raise_for_status()
    return sorted(
        model["id"]
        for model in response.json().get("data", [])
        if _is_free(model) and not any(skip in model["id"] for skip in _NOT_CHAT)
    )


async def probe(
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    *,
    timeout: float = 90.0,
) -> dict[str, Any]:
    """Send one streaming request and time its first content token.

    Args:
        model: OpenRouter model id.
        messages: The prompt.
        max_tokens: Generation cap.
        timeout: Give up after this many seconds.

    Returns:
        Timing and text, or an ``error`` key describing the failure.
    """
    import httpx

    from app.core.config import settings

    started = time.perf_counter()
    first: float | None = None
    chunks: list[str] = []
    finish: str | None = None

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                f"{settings.openrouter_base_url.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://velox.ai",
                    "X-Title": "Velox-AI",
                },
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": 0.3,
                    "stream": True,
                },
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    return {
                        "model": model,
                        "error": f"HTTP {response.status_code}: {body[:120].decode(errors='replace')}",
                        "total": time.perf_counter() - started,
                    }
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
                    # OpenRouter reports mid-stream upstream failures this way,
                    # which would otherwise look like a model that said nothing.
                    if chunk.get("error"):
                        return {
                            "model": model,
                            "error": f"stream error: {str(chunk['error'])[:120]}",
                            "total": time.perf_counter() - started,
                        }
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    text = delta.get("content")
                    if text:
                        if first is None:
                            first = time.perf_counter() - started
                        chunks.append(text)
                    if choices[0].get("finish_reason"):
                        finish = choices[0]["finish_reason"]
    except httpx.HTTPError as exc:
        return {
            "model": model,
            "error": f"{type(exc).__name__}: {str(exc)[:100]}",
            "total": time.perf_counter() - started,
        }

    return {
        "model": model,
        "first": first,
        "total": time.perf_counter() - started,
        "text": "".join(chunks).strip(),
        "finish": finish,
    }


async def sweep(models: list[str], concurrency: int) -> list[dict[str, Any]]:
    """Probe every model, a few at a time.

    Concurrent so that eighteen models do not take eighteen queue waits, and
    bounded so the sweep does not become the load that makes everything slow.
    The winners are re-measured sequentially on the real prompt before anything
    is concluded from this pass.
    """
    limit = asyncio.Semaphore(concurrency)
    messages = [{"role": "user", "content": PROBE_PROMPT}]

    async def one(model: str) -> dict[str, Any]:
        async with limit:
            result = await probe(model, messages, PROBE_MAX_TOKENS)
        if "error" in result:
            print(f"  {model:<52} {result['total']:5.1f}s  {result['error'][:60]}")
        elif result["first"] is None:
            print(f"  {model:<52} {result['total']:5.1f}s  no content (finish={result['finish']})")
        else:
            print(f"  {model:<52} ttft {result['first']:5.1f}s  total {result['total']:5.1f}s")
        return result

    return list(await asyncio.gather(*(one(model) for model in models)))


def ranked(results: list[dict[str, Any]]) -> list[str]:
    """Models that produced content, fastest first."""
    usable = [r for r in results if r.get("first") is not None]
    return [r["model"] for r in sorted(usable, key=lambda r: r["first"])]


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="append", help="Model id; repeatable")
    parser.add_argument("--arabic", action="store_true", help="Run the real Arabic reply")
    parser.add_argument("--runs", type=int, default=2, help="Arabic runs per model")
    parser.add_argument("--top", type=int, default=5, help="Fastest N to test in Arabic")
    parser.add_argument("--concurrency", type=int, default=4, help="Parallel probes")
    args = parser.parse_args()

    from app.core.config import settings

    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set; nothing can be measured")
        return 1

    if args.model:
        candidates = args.model
    else:
        candidates = await list_free_models()
        print(f"{len(candidates)} free chat model(s) in the OpenRouter catalogue")

    print(f"\n--- time to first token (trivial prompt: pure queue) ---")
    results = await sweep(candidates, args.concurrency)

    order = ranked(results)
    if not order:
        print("\nno free model produced any content")
        return 1

    print(f"\n--- fastest {min(args.top, len(order))} on the real Arabic reply ---")
    if not args.arabic:
        print("(pass --arabic to run this; it costs one request per model per run)")
        print("ranked fastest first: " + ", ".join(order))
        return 0

    messages = [
        {"role": "system", "content": ARABIC_SYSTEM + ARABIC_KNOWLEDGE},
        {"role": "user", "content": ARABIC_QUESTION},
    ]
    # Sequential, one model at a time: a concurrent measurement of the thing
    # being compared is not a measurement.
    for model in order[: args.top]:
        for run in range(1, args.runs + 1):
            result = await probe(model, messages, ARABIC_MAX_TOKENS, timeout=120)
            if "error" in result:
                print(f"  {model} run {run}: {result['error'][:100]}")
                continue
            first = result["first"]
            ttft = f"{first:.1f}s" if first is not None else "never"
            print(
                f"  {model} run {run}: ttft {ttft}  total {result['total']:.1f}s  "
                f"finish={result['finish']}"
            )
            print(f"      {result['text'][:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
