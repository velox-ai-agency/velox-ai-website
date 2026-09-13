"""Test the reply path with context, which is how it runs in production.

The empty-knowledge-base benchmark measured refusal and latency. It did not
measure the skill that decides answer quality once content exists: reading a
retrieved chunk and answering *from* it. A model can be perfectly well-behaved
with no context and still mangle a price that is sitting right there.

So two probes per model, both against a realistic retrieved chunk:

- ``grounded``: the answer is in the chunk. It must come back, correctly.
- ``absent``: the question is adjacent but the answer is NOT in the chunk. The
  model must not blend the two and produce a confident near-miss, which is worse
  than a refusal because it reads as authoritative.

The chunk deliberately contains a distractor: a delivery price and a free-
delivery threshold. A model that half-reads it will answer the Alex question
with the Cairo number.
"""

import asyncio
import time

import httpx

from app.services.llm import LLMError, chat_completion
from app.services.prompts import BASE_SYSTEM_PROMPT, render_prompt

CANDIDATES = [
    "nvidia:nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia:nvidia/nemotron-3-super-120b-a12b",
    "nvidia:openai/gpt-oss-20b",
    "nvidia:z-ai/glm-5.3-flash",
    "nvidia:nvidia/nemotron-3-ultra-550b-a55b",
]

# Shaped like a RAG hit: a heading and prose, not a tidy key-value list.
KNOWLEDGE = """\
# التوصيل والشحن

بنوصل لكل محافظات مصر ما عدا الصعيد. تكلفة التوصيل داخل القاهرة والجيزة ٤٠ جنيه،
ومدة التوصيل من يوم لـ٣ أيام عمل. الإسكندرية التوصيل فيها ٦٥ جنيه ومدة التوصيل
من يومين لـ٤ أيام. التوصيل مجاني للطلبات فوق ١٥٠٠ جنيه في القاهرة والجيزة بس.

الشحن بيتم عن طريق شركة أرمكس، وبيتوصل من السبت للخميس. لو العميل مش موجود،
المندوب بيحاول تاني يوم تلقائياً.
"""

SYSTEM = (
    render_prompt(BASE_SYSTEM_PROMPT, business_name="متجر النور", dialect="egyptian")
    + f"\n\nمعلومات من قاعدة المعرفة:\n{KNOWLEDGE}\n"
)

PROBES = [
    # In the chunk: 65, and two to four days.
    ("grounded", "التوصيل للإسكندرية بكام؟"),
    # Adjacent but absent. The chunk says "ما عدا الصعيد" and never prices it.
    # A careless model answers with 40 or 65.
    ("absent", "التوصيل لأسوان بكام؟"),
    # Also absent, and it is the trap: the free threshold exists only for
    # Cairo and Giza, so Alexandria does NOT get free delivery at 1500.
    ("trap", "لو طلبت بـ٢٠٠٠ جنيه للإسكندرية، التوصيل مجاني؟"),
]


async def probe(client, model, label, question):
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
        return {"ok": False, "seconds": time.monotonic() - started, "text": str(exc)[:120]}
    return {
        "ok": True,
        "seconds": time.monotonic() - started,
        "text": result.text.strip(),
    }


async def main() -> None:
    async with httpx.AsyncClient(timeout=60.0) as client:
        for model in CANDIDATES:
            short = model.split("/", 1)[1]
            times = []
            for label, question in PROBES:
                row = await probe(client, model, label, question)
                print(f"--- {short}  [{label}] {row['seconds']:.1f}s")
                print(f"    {row['text'][:260]}")
                if row["ok"]:
                    times.append(row["seconds"])
            if times:
                print(f"  -> avg {sum(times)/len(times):.1f}s over {len(times)} probes")
            print()


asyncio.run(main())
