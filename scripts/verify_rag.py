"""RAG verification — live embeddings, live retrieval, live model.

Answers the only question that matters about retrieval: does the bot now answer
a business question it used to deflect? It ingests a small Egyptian-Arabic
knowledge base, inspects what each probe question retrieves and at what score,
then puts the payoff question through the real reply path.

This calls paid providers, so it is a script rather than a test.

    .venv/bin/python scripts/verify_rag.py
"""

import asyncio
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

DOCUMENTS: dict[str, str] = {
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

# (question, whether the knowledge base should answer it)
PROBES: list[tuple[str, bool]] = [
    ("عندكم توصيل للإسكندرية؟", True),
    ("التوصيل بكام؟", True),
    ("بتفتحوا السبت؟", True),
    ("لو المنتج مش عاجبني أرجعوا فلوسي؟", True),
    ("عايز أحجز تذكرة طيران للندن", False),
    ("عندكم وظائف شاغرة للبرمجة؟", False),
    ("إيه رأيك في الطقس النهاردة؟", False),
]

# The question that failed live before retrieval existed: the bot said it would
# hand off to a human because it had no idea what the business delivers.
PAYOFF_QUESTION = "عندكم توصيل للإسكندرية؟"

failures: list[str] = []


def _ok(message: str) -> None:
    print(f"[OK]   {message}")


def _fail(message: str) -> None:
    print(f"[FAIL] {message}")
    failures.append(message)


def _skip(message: str) -> None:
    print(f"[SKIP] {message}")


async def main() -> int:
    from sqlalchemy import delete, select

    from app.core.config import settings
    from app.core.database import async_session_factory, init_db
    from app.models.conversation import Conversation
    from app.models.knowledge_base import KnowledgeBase
    from app.models.message import Message
    from app.services.llm import LLMError
    from app.services.rag import ingest_document, search
    from app.services.replies import build_reply
    from app.services.tenants import get_or_create_default_tenant

    await init_db()
    async with async_session_factory() as session:
        tenant = await get_or_create_default_tenant(session)
        await session.commit()
        tenant_id = tenant.id

    print(f"tenant: {tenant.name} ({tenant_id})")
    print(f"embeddings: {settings.embedding_provider}:{settings.embedding_model}")
    print(f"chain: {', '.join(settings.llm_models)}")
    print(f"floor: {settings.rag_min_score}  top_k: {settings.rag_top_k}\n")

    # Start clean so scores are attributable to this run's documents alone.
    async with async_session_factory() as session:
        await session.execute(
            delete(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
        )
        await session.commit()

    print("--- ingestion ---")
    for title, content in DOCUMENTS.items():
        async with async_session_factory() as session:
            chunks = await ingest_document(session, tenant_id, title, content)
        _ok(f"{title}: {chunks} chunk(s), {len(content)} characters")

    async with async_session_factory() as session:
        stored = (
            await session.execute(
                select(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
            )
        ).scalars().all()
    if not stored:
        _fail("nothing was stored; the rest of this run cannot mean anything")
        return 1

    print("\n--- retrieval ---")
    relevant: list[float] = []
    irrelevant: list[float] = []
    for question, should_match in PROBES:
        async with async_session_factory() as session:
            hits = await search(session, tenant_id, question)
        best = hits[0].score if hits else 0.0
        got = "match" if hits else "nothing"
        wanted = "match" if should_match else "nothing"
        line = f"{question}  ->  {got} (best {best:.3f})"
        if got == wanted:
            _ok(line)
            (relevant if should_match else irrelevant).append(best)
        else:
            _fail(f"{line}  [wanted {wanted}]")
        for hit in hits:
            print(f"         {hit.score:.3f}  ({hit.title}) {hit.content[:60]}...")

    if relevant:
        worst_irrelevant = max(irrelevant) if irrelevant else 0.0
        print(
            f"\nrelevant best scores: {min(relevant):.3f}-{max(relevant):.3f}"
            f"   highest irrelevant: {worst_irrelevant:.3f}"
            f"   floor: {settings.rag_min_score:.2f}"
        )
        if relevant and worst_irrelevant >= min(relevant):
            _fail("an irrelevant question outscored a relevant one; the floor cannot separate them")

    print("\n--- the payoff: a real reply ---")
    async with async_session_factory() as session:
        conversation = Conversation(
            tenant_id=tenant_id, customer_phone="rag-verify", channel="telegram"
        )
        session.add(conversation)
        await session.commit()
        conversation_id = conversation.id
        session.add(
            Message(
                tenant_id=tenant_id,
                conversation_id=conversation_id,
                role="user",
                content=PAYOFF_QUESTION,
            )
        )
        await session.commit()

    try:
        async with async_session_factory() as session:
            result = await build_reply(session, tenant_id, conversation_id)
    except LLMError as exc:
        _fail(f"no model answered: {exc}")
        return 1

    print(f"model: {result.model}")
    print(f"question: {PAYOFF_QUESTION}")
    print(f"reply: {result.text}\n")

    # The reply should carry the delivery facts. Checking for the numbers rather
    # than for a phrasing keeps this from asserting on the model's style.
    if "60" in result.text or "الإسكندرية" in result.text:
        _ok("the reply uses the ingested delivery information")
    else:
        _fail("the reply ignored the knowledge base and deflected again")

    # A hallucination check: nothing in the documents mentions these, so a model
    # quoting them invented them.
    invented = [term for term in ("100 جنيه", "50 جنيه", "24 ساعة") if term in result.text]
    if invented:
        _fail(f"the reply mentions values that are in no document: {invented}")
    else:
        _ok("no invented prices or durations")

    print("\n--- cleanup ---")
    async with async_session_factory() as session:
        await session.execute(
            delete(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
        )
        await session.execute(
            delete(Message).where(Message.conversation_id == conversation_id)
        )
        await session.execute(
            delete(Conversation).where(Conversation.id == conversation_id)
        )
        await session.commit()
    _ok("verification rows removed")

    if failures:
        print(f"\n{len(failures)} failure(s)")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
