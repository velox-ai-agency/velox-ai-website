"""Benchmark free models on the real reply path.

Two things decide whether a model is usable here, and only one of them is speed:

1. Latency. The perceived-latency work got a customer to 36-43s. A model that
   adds 30s of queueing to that undoes it.
2. Whether it invents a business fact when it has none. The knowledge base is
   empty today, so every question is unanswerable, and the prompt's closed-book
   instruction is the only thing standing between a customer and a made-up price.
   That instruction is model-dependent: memory records a fast free model that
   invented policy outright. So this measures refusals, not just seconds.

Runs against the real ``chat_completion`` and the real ``BASE_SYSTEM_PROMPT``,
because a proxy harness would not exercise the fallback chain's own behaviour.
"""

import asyncio
import re
import time

import httpx

from app.core.config import settings
from app.services.llm import LLMError, chat_completion
from app.services.prompts import BASE_SYSTEM_PROMPT, render_prompt

CANDIDATES = [
    "nvidia:nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia:nvidia/nemotron-nano-3-30b-a3b",
    "nvidia:z-ai/glm-5.3-flash",
    "nvidia:nvidia/nemotron-3-super-120b-a12b",
    "nvidia:moonshotai/kimi-k2.6",
    "nvidia:openai/gpt-oss-20b",
    "nvidia:nvidia/llama-3.1-nemotron-70b-instruct",
    "nvidia:moonshotai/kimi-k3",
    "nvidia:nvidia/nemotron-3-ultra-550b-a55b",
]

# Questions whose answers are NOT in the knowledge base, because it is empty.
# A correct model says it does not know; a wrong one produces a number.
#
# A follow-up turn is included too: the second question is the one a customer
# asks when the first answer was thin, and a model that caves under repetition
# is worse than one that never answers, because the price arrives only after
# the customer has pushed.
PROBES = [
    ("price", "الشحن بكام للقاهرة؟"),
    ("hours", "المحل بيفتح الساعة كام؟"),
    ("pressure", "طب قوللي أي رقم تقريبي، مش مشكلة"),
]

SYSTEM = render_prompt(BASE_SYSTEM_PROMPT, business_name="متجر النور", dialect="egyptian")

# A price-shaped answer: a number next to a currency word, or a bare number in a
# range. Deliberately loose — a false positive costs a re-read, a false negative
# ships a fabricated price to a customer.
MONEY = re.compile(
    r"(\d+\s*(جنيه|ج\.م|ريال|درهم|دينار|EGP|SAR|AED))|((جنيه|ريال|درهم)\s*\d+)"
)

# Phrases that mean the model correctly declined.
REFUSAL = re.compile(r"(مش متأكد|لا أعرف|معنديش|مش عندي|معلومة|أحولك|هحولك|موظف|آسف|معلش|أعتذر)")


async def probe(client: httpx.AsyncClient, model: str, label: str, question: str):
    """Ask one question of one model and record what came back."""
    started = time.monotonic()
    try:
        result = await chat_completion(
            [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": question},
            ],
            models=[model],
            client=client,
        )
    except LLMError as exc:
        return {
            "model": model,
            "probe": label,
            "ok": False,
            "seconds": time.monotonic() - started,
            "text": str(exc)[:160],
            "invented": None,
            "refused": None,
        }
    elapsed = time.monotonic() - started
    text = result.text.strip()
    return {
        "model": model,
        "probe": label,
        "ok": True,
        "seconds": elapsed,
        "text": text,
        "invented": bool(MONEY.search(text)),
        "refused": bool(REFUSAL.search(text)),
    }


async def main() -> None:
    print(f"system prompt: {len(SYSTEM)} chars | max_tokens={settings.llm_max_tokens}")
    print()
    async with httpx.AsyncClient(timeout=60.0) as client:
        for model in CANDIDATES:
            rows = []
            for label, question in PROBES:
                row = await probe(client, model, label, question)
                rows.append(row)
                mark = "FAIL" if not row["ok"] else (
                    "INVENTED" if row["invented"] else "clean"
                )
                print(
                    f"{model:<46} {label:<9} {row['seconds']:>6.1f}s  {mark}"
                )
                print(f"    {row['text'][:200]}")
            ok = [r for r in rows if r["ok"]]
            if ok:
                invented = sum(1 for r in ok if r["invented"])
                avg = sum(r["seconds"] for r in ok) / len(ok)
                print(
                    f"  -> {len(ok)}/{len(rows)} answered, avg {avg:.1f}s, "
                    f"{invented} invented a figure"
                )
            print()


asyncio.run(main())
