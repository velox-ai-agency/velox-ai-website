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

# (query, the document that should answer it, or None when nothing should)
QUERIES: list[tuple[str, str | None]] = [
    ("التوصيل بكام؟", "التوصيل والشحن"),
    ("الشحن بكام؟", "التوصيل والشحن"),
    ("بكام التوصيل", "التوصيل والشحن"),
    ("كام رسوم الشحن", "التوصيل والشحن"),
    ("عندكم توصيل للإسكندرية؟", "التوصيل والشحن"),
    ("التوصيل لأسوان بكام؟", "التوصيل والشحن"),
    ("بتوصلوا لأسوان؟", "التوصيل والشحن"),
    ("بتفتحوا السبت؟", "مواعيد العمل"),
    ("مواعيدكم إيه؟", "مواعيد العمل"),
    ("بتقفلوا الساعة كام؟", "مواعيد العمل"),
    ("لو المنتج مش عاجبني أرجعوا فلوسي؟", "الاستبدال والاسترجاع"),
    ("ينفع أستبدل المنتج؟", "الاستبدال والاسترجاع"),
    ("عايز أحجز تذكرة طيران للندن", None),
    ("عندكم وظائف شاغرة للبرمجة؟", None),
    ("إيه رأيك في الطقس النهاردة؟", None),
    ("عايز أفتح حساب بنكي", None),
    ("السلام عليكم", None),
    ("ممكن حد يكلمني", None),
]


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


async def try_model(model: str, base_url: str, key: str) -> dict | None:
    """Embed the calibration set with one model and score its separation.

    Args:
        model: Model id to call.
        base_url: Provider base URL.
        key: Provider API key.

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
        titles = list(PASSAGES)
        passage_vectors = await embed([PASSAGES[t] for t in titles], "passage")
        query_vectors = await embed([q for q, _ in QUERIES], "query")
    except (RuntimeError, KeyError, ValueError) as exc:
        print(f"[SKIP] {model}: {exc}")
        return None

    dimensions = len(passage_vectors[0])
    relevant: list[float] = []
    irrelevant: list[float] = []
    wrong_document = 0
    per_query: list[tuple[str, str, float, str | None]] = []

    for (query, expected), vector in zip(QUERIES, query_vectors):
        scored = sorted(
            ((cosine(vector, pv), title) for title, pv in zip(titles, passage_vectors)),
            reverse=True,
        )
        top_score, top_title = scored[0]
        per_query.append((query, top_title, top_score, expected))
        if expected is None:
            irrelevant.append(top_score)
        else:
            relevant.append(top_score)
            if top_title != expected:
                wrong_document += 1

    return {
        "model": model,
        "dimensions": dimensions,
        "relevant": relevant,
        "irrelevant": irrelevant,
        "wrong_document": wrong_document,
        "per_query": per_query,
    }


def report(result: dict) -> None:
    """Print one model's per-query scores and its separation."""
    print(f"\n=== {result['model']}  ({result['dimensions']} dims) ===")
    for query, top_title, score, expected in result["per_query"]:
        if expected is None:
            mark = "ok " if True else ""
            print(f"  {score:+.3f}  {mark} {query}   -> {top_title}")
        else:
            hit = "ok " if top_title == expected else "MISS"
            print(f"  {score:+.3f}  {hit} {query}   -> {top_title}")

    relevant, irrelevant = result["relevant"], result["irrelevant"]
    lowest_relevant, highest_irrelevant = min(relevant), max(irrelevant)
    print(f"  relevant   {lowest_relevant:+.3f} .. {max(relevant):+.3f}")
    print(f"  irrelevant {min(irrelevant):+.3f} .. {highest_irrelevant:+.3f}")
    print(f"  wrong document: {result['wrong_document']}/{len(relevant)}")
    if highest_irrelevant < lowest_relevant:
        floor = (highest_irrelevant + lowest_relevant) / 2
        print(
            f"  SEPARABLE: floor {floor:.3f} "
            f"(margin {lowest_relevant - highest_irrelevant:+.3f})"
        )
    else:
        overlap = highest_irrelevant - lowest_relevant
        print(f"  NOT SEPARABLE: the classes overlap by {overlap:.3f}")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="append", help="Model id; repeatable")
    parser.add_argument(
        "--discover", action="store_true", help="Test every embedding model in the catalogue"
    )
    args = parser.parse_args()

    import httpx

    from app.core.config import settings

    base_url = settings.nvidia_base_url
    key = settings.nvidia_api_key
    if not key:
        print("NVIDIA_API_KEY is not set; nothing can be measured")
        return 1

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
        result = await try_model(model, base_url, key)
        if result is not None:
            report(result)
            results.append(result)

    if not results:
        print("\nno usable embedding model")
        return 1

    print("\n=== summary ===")
    for result in sorted(
        results,
        key=lambda r: (
            max(r["irrelevant"]) >= min(r["relevant"]),  # separable models first
            r["wrong_document"],
            -min(r["relevant"]),
        ),
    ):
        separable = max(result["irrelevant"]) < min(result["relevant"])
        print(
            f"{'SEPARABLE  ' if separable else 'overlapping'} "
            f"{result['model']:<45} {result['dimensions']:>5} dims  "
            f"rel>={min(result['relevant']):+.3f}  irr<={max(result['irrelevant']):+.3f}  "
            f"misses={result['wrong_document']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
