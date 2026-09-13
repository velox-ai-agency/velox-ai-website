"""Retrieval calibration — pick an embedding model and a relevance floor.

The score floor is the whole safety mechanism in retrieval: below it nothing is
injected, above it the model is handed text it may quote. Setting it by feel is
how a bot ends up quoting a delivery price for a question about flights, so this
measures it instead.

It embeds a small Egyptian-Arabic knowledge base and a labelled query set with
every embedding model the provider offers, then reports for each one whether the
two classes separate at all — and if so, where. A model whose relevant and
irrelevant scores overlap cannot be floored safely at any threshold, and is
rejected on that basis rather than on a leaderboard.

This calls paid providers.

    .venv/bin/python scripts/calibrate_retrieval.py
    .venv/bin/python scripts/calibrate_retrieval.py --model nvidia/arctic-embed-l
"""

import argparse
import asyncio
import math
import os
import pathlib
import sys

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

PASSAGES: dict[str, str] = {
    "التوصيل والشحن": (
        "التوصيل متاح لجميع محافظات مصر. تكلفة التوصيل داخل القاهرة والجيزة 35 جنيه "
        "لأي أوردر، وخارج القاهرة 60 جنيه. التوصيل للإسكندرية متاح خلال 3 أيام عمل. "
        "الأوردرات اللي بتتطلب قبل الساعة 2 الظهر بتتشاف في نفس اليوم."
    ),
    "مواعيد العمل": (
        "مواعيد العمل من السبت للخميس، من 10 الصباح لحد 10 بالليل. الجمعة إجازة. "
        "خدمة العملاء متاحة على الواتساب في نفس المواعيد."
    ),
    "الاستبدال والاسترجاع": (
        "الاستبدال متاح خلال 14 يوم من تاريخ الاستلام بشرط إن المنتج بحالته الأصلية. "
        "الاسترجاع بيتم خلال 5 أيام عمل من يوم الموافقة، والفلوس بترجع لنفس طريقة الدفع."
    ),
}

# (question, the document that should answer it)
RELEVANT: list[tuple[str, str]] = [
    # delivery
    ("التوصيل بكام؟", "التوصيل والشحن"),
    ("الشحن بكام؟", "التوصيل والشحن"),
    ("بكام التوصيل", "التوصيل والشحن"),
    ("كام رسوم الشحن", "التوصيل والشحن"),
    ("عندكم توصيل للإسكندرية؟", "التوصيل والشحن"),
    ("التوصيل لأسوان بكام؟", "التوصيل والشحن"),
    ("بتوصلوا لأسوان؟", "التوصيل والشحن"),
    ("التوصيل بياخد كام يوم؟", "التوصيل والشحن"),
    ("بتوصلوا للمحافظات كلها؟", "التوصيل والشحن"),
    # hours
    ("بتفتحوا السبت؟", "مواعيد العمل"),
    ("مواعيدكم إيه؟", "مواعيد العمل"),
    ("بتقفلوا الساعة كام؟", "مواعيد العمل"),
    ("بتشتغلوا الجمعة؟", "مواعيد العمل"),
    ("من امتى لامتى فاتحين؟", "مواعيد العمل"),
    # returns
    ("لو المنتج مش عاجبني أرجعوا فلوسي؟", "الاستبدال والاسترجاع"),
    ("ينفع أستبدل المنتج؟", "الاستبدال والاسترجاع"),
    ("أقدر أرجّع المنتج بعد ما أستلمه؟", "الاستبدال والاسترجاع"),
    ("الفلوس بترجع بعد قد إيه؟", "الاستبدال والاسترجاع"),
]

# Questions about something else entirely. A leak here injects text that shares
# no topic with the question, so there is nothing in it to mistake for an
# answer. These are the easy negatives.
OUT_OF_DOMAIN: list[str] = [
    "عايز أحجز تذكرة طيران للندن",
    "عندكم وظائف شاغرة للبرمجة؟",
    "إيه رأيك في الطقس النهاردة؟",
    "عايز أفتح حساب بنكي",
    "السلام عليكم",
    "ممكن حد يكلمني",
    "إيه أفضل مكان أتعشى فيه؟",
]

# Questions about *this* business that no document covers. These are the ones
# that decide the floor: a leak hands the model material that looks like an
# answer to the question asked and is not one, which is how a bot ends up
# quoting delivery terms in reply to a payment question.
ADJACENT: list[str] = [
    "بتقبلوا فيزا؟",
    "فيه خصم على الكمية؟",
    "بتعملوا فاتورة ضريبية؟",
    "عندكم فرع في الجيزة؟",
    "المنتج ده أصلي ولا تقليد؟",
    "بتشتغلوا بالعمولة؟",
    "ممكن أدفع عند الاستلام؟",
]

QUERIES: list[tuple[str, str | None]] = (
    list(RELEVANT)
    + [(question, None) for question in OUT_OF_DOMAIN]
    + [(question, None) for question in ADJACENT]
)


def cosine(first: list[float], second: list[float]) -> float:
    """Cosine similarity, matching what pgvector's ``<=>`` computes.

    Args:
        first: One vector.
        second: The other.

    Returns:
        The similarity in [-1, 1].
    """
    dot = sum(a * b for a, b in zip(first, second))
    norm = math.sqrt(sum(a * a for a in first)) * math.sqrt(sum(b * b for b in second))
    return dot / norm if norm else 0.0


async def try_model(
    model: str, base_url: str, key: str, passage_texts: dict[str, str]
) -> dict | None:
    """Embed the calibration set with one model and score its separation.

    Args:
        model: Model id to call.
        base_url: Provider base URL.
        key: Provider API key.
        passage_texts: The exact text each passage is embedded as.

    Returns:
        The results, or None if the model is unusable for this account.
    """
    import httpx

    async def embed(texts: list[str], input_type: str) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                f"{base_url.rstrip('/')}/embeddings",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "input": texts, "input_type": input_type},
            )
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:120]}")
        payload = response.json()
        if payload.get("error"):
            raise RuntimeError(str(payload["error"])[:120])
        data = sorted(payload["data"], key=lambda item: item.get("index", 0))
        return [item["embedding"] for item in data]

    try:
        titles = list(passage_texts)
        passage_vectors = await embed([passage_texts[t] for t in titles], "passage")
        query_vectors = await embed([q for q, _ in QUERIES], "query")
    except (RuntimeError, KeyError, ValueError) as exc:
        print(f"[SKIP] {model}: {exc}")
        return None

    dimensions = len(passage_vectors[0])
    per_query: list[tuple[str, str, float, str | None]] = []
    scores: dict[str, float] = {}

    for (query, expected), vector in zip(QUERIES, query_vectors):
        scored = sorted(
            ((cosine(vector, pv), title) for title, pv in zip(titles, passage_vectors)),
            reverse=True,
        )
        top_score, top_title = scored[0]
        per_query.append((query, top_title, top_score, expected))
        scores[query] = top_score

    return {
        "model": model,
        "dimensions": dimensions,
        "scores": scores,
        "wrong_document": sum(
            1 for query, title, _, expected in per_query if expected and title != expected
        ),
        "per_query": per_query,
    }


def operating_points(scores: dict[str, float]) -> list[tuple[float, int, int, int]]:
    """Every floor worth considering, and what it costs.

    Args:
        scores: Query text to its best-chunk score.

    Returns:
        ``(floor, relevant kept, adjacent leaks, out-of-domain leaks)`` for each
        distinct score, so the trade is read off data rather than chosen.
    """
    relevant = [scores[q] for q, _ in RELEVANT]
    adjacent = [scores[q] for q in ADJACENT]
    out_of_domain = [scores[q] for q in OUT_OF_DOMAIN]

    points = []
    for floor in sorted({round(score, 3) for score in relevant + adjacent}):
        points.append(
            (
                floor,
                sum(1 for score in relevant if score >= floor),
                sum(1 for score in adjacent if score >= floor),
                sum(1 for score in out_of_domain if score >= floor),
            )
        )
    return points


def report(result: dict) -> None:
    """Print one model's per-query scores and what each floor would cost."""
    scores = result["scores"]
    print(f"\n=== {result['model']}  ({result['dimensions']} dims) ===")

    for label, questions in (
        ("relevant", [q for q, _ in RELEVANT]),
        ("adjacent", ADJACENT),
        ("out-of-domain", OUT_OF_DOMAIN),
    ):
        print(f"  {label}:")
        for question in questions:
            expected = dict(RELEVANT).get(question)
            top_title = next(
                title for query, title, _, _ in result["per_query"] if query == question
            )
            mark = ""
            if expected is not None:
                mark = "ok  " if top_title == expected else "MISS"
            print(f"    {scores[question]:+.3f}  {mark}{question}  -> {top_title}")

    relevant = [scores[q] for q, _ in RELEVANT]
    adjacent = [scores[q] for q in ADJACENT]
    out_of_domain = [scores[q] for q in OUT_OF_DOMAIN]
    print(f"  relevant      {min(relevant):+.3f} .. {max(relevant):+.3f}")
    print(f"  adjacent      {min(adjacent):+.3f} .. {max(adjacent):+.3f}")
    print(f"  out-of-domain {min(out_of_domain):+.3f} .. {max(out_of_domain):+.3f}")
    print(f"  worst-case document choice: {result['wrong_document']}/{len(relevant)} wrong")

    best = max(adjacent)
    print("  floor -> relevant kept | adjacent leaked | out-of-domain leaked")
    for floor, kept, adjacent_leaks, domain_leaks in operating_points(scores):
        marker = "  <- clean" if adjacent_leaks == 0 else ""
        print(
            f"    {floor:.3f} -> {kept:2d}/{len(relevant)}"
            f" | {adjacent_leaks}/{len(adjacent)}"
            f" | {domain_leaks}/{len(out_of_domain)}{marker}"
        )
    print(f"  (highest adjacent score is {best:+.3f}; a floor must clear it to be clean)")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="append", help="Model id; repeatable")
    parser.add_argument(
        "--discover", action="store_true", help="Test every embedding model in the catalogue"
    )
    parser.add_argument(
        "--questions",
        action="store_true",
        help="Embed generated customer questions alongside each passage, the way "
        "ingestion does when RAG_GENERATE_QUESTIONS is on (uses the model chain)",
    )
    args = parser.parse_args()

    import httpx

    from app.core.config import settings
    from app.services.rag import embedding_text

    base_url = settings.nvidia_base_url
    key = settings.nvidia_api_key
    if not key:
        print("NVIDIA_API_KEY is not set; nothing can be measured")
        return 1

    # The baseline is what ingestion does today: title and body, no questions.
    passage_texts = {title: f"{title}: {body}" for title, body in PASSAGES.items()}

    if args.questions:
        from app.services.rag import generate_questions

        print("generating questions per passage (live model calls)...")
        for title, body in PASSAGES.items():
            questions = await generate_questions(body, title=title)
            print(f"  {title}: {questions}")
            passage_texts[title] = embedding_text(title, body, questions)
        print()

    if args.model:
        candidates = args.model
    elif args.discover:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.get(
                f"{base_url.rstrip('/')}/models",
                headers={"Authorization": f"Bearer {key}"},
            )
        candidates = [
            m["id"] for m in response.json().get("data", []) if "embed" in m["id"].lower()
        ]
    else:
        candidates = [settings.embedding_model]

    print(f"provider: {base_url}")
    print(f"{len(candidates)} candidate(s): {', '.join(candidates)}")

    results = []
    for model in candidates:
        result = await try_model(model, base_url, key, passage_texts)
        if result is not None:
            report(result)
            results.append(result)

    if not results:
        print("\nno usable embedding model")
        return 1

    print("\n=== summary ===")
    for result in results:
        scores = result["scores"]
        adjacent = [scores[q] for q in ADJACENT]
        clean = [
            point
            for point in operating_points(scores)
            if point[2] == 0  # no adjacent leak
        ]
        best_clean = max(clean, key=lambda point: point[1]) if clean else None
        print(
            f"{result['model']:<45} {result['dimensions']:>5} dims  "
            f"relevant>={min(scores[q] for q, _ in RELEVANT):+.3f}  "
            f"adjacent<={max(adjacent):+.3f}  "
            f"misses={result['wrong_document']}"
        )
        if best_clean is None:
            print("    no floor avoids an adjacent leak")
        else:
            floor, kept, _, _ = best_clean
            print(
                f"    cleanest floor {floor:.3f}: keeps {kept}/{len(RELEVANT)} relevant, "
                f"leaks nothing adjacent"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
