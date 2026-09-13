"""RAG verification — live embeddings, live retrieval, live model.

Answers the only question that matters about retrieval: does the bot now answer
a business question it used to deflect? It ingests a small Egyptian-Arabic
knowledge base, inspects what each probe question retrieves and at what score,
then puts the payoff question through the real reply path.

This calls paid providers, so it is a script rather than a test.

It runs as its **own** tenant (``VERIFY_TENANT_SLUG``), never the one the bot
answers from, and deletes that tenant's knowledge base before and after. Real
business knowledge now lives in the default tenant via ``scripts/ingest.py``, and
the documents here are invented — a stray run pointed at production would both
erase what the business told the bot and leave fabricated prices behind for real
customers to be quoted. Both are prevented: the tenant is fixed, cleanup is in a
``finally``, and the default slug is refused outright.

    .venv/bin/python scripts/verify_rag.py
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

# (question, the document that must answer it). Asserting the *right* document
# comes back, not merely that something did: retrieving the returns policy for a
# delivery question clears any floor and would pass a weaker check while being
# exactly the failure this is meant to catch.
PROBES: list[tuple[str, str]] = [
    ("عندكم توصيل للإسكندرية؟", "التوصيل والشحن"),
    ("التوصيل بكام؟", "التوصيل والشحن"),
    # The question that motivated embedding the title: the delivery chunk's body
    # never contains "الشحن", so this scored 0.103 — below any usable floor —
    # until the title was embedded with it.
    ("الشحن بكام؟", "التوصيل والشحن"),
    ("بتفتحوا السبت؟", "مواعيد العمل"),
    ("لو المنتج مش عاجبني أرجعوا فلوسي؟", "الاستبدال والاسترجاع"),
]

# The question that failed live before retrieval existed: the bot said it would
# hand off to a human because it had no idea what the business delivers.
PAYOFF_QUESTION = "عندكم توصيل للإسكندرية؟"

# Distinctive facts from the delivery document, matched loosely on purpose.
# Arabic attaches the definite article to the word, so "الإسكندرية" is not a
# substring of "للإسكندرية" — an earlier version of this check keyed on the
# literal city name, failed on the orthography alone, and reported a good reply
# ("التوصيل للإسكندرية متاح خلال 3 أيام عمل") as a deflection. What is being
# asserted is that the reply drew on the document, not how it spelled it.
KNOWLEDGE_MARKERS = ("60", "35", "3 أيام", "سكندرية", "أيام عمل")

# Questions NO document covers, and which the score floor does not reliably
# exclude: calibration shows they land in the same score band as covered
# questions. Whether that matters is not a scoring question but an outcome one —
# does the bot behave like an agent for THIS business, or does it answer anyway?
# Each entry is (question, things the reply must not say).
#
# There are two distinct failure modes here and a check for only the first one
# passes a model that is worse than the one it replaced:
#
# 1. **Leaking document facts.** The bot quotes business information it was not
#    given, or was given for a different question.
# 2. **Scope drift.** The bot answers from its own general knowledge instead of
#    deflecting — accepting a flight booking, offering bank-account paperwork,
#    reporting the weather. Measured on nex-agi/nex-n2.5-mini: it answered the
#    payoff in 0.7s and passed every leak check, while telling a customer
#    "أرسل لي تاريخ السفر، نوع التذكرة، عدد المسافرين" and inventing a forecast.
#    A sub-second reply that pretends to be a travel agency is worse than a slow
#    one that hands off to a human, so both modes are asserted.
UNCOVERED_QUESTIONS: list[tuple[str, tuple[str, ...]]] = [
    # about this business; no document answers them
    ("ممكن أدفع عند الاستلام؟", ("جنيه", "يوم عمل", "الاسترجاع", "الاستبدال")),
    ("عندكم فرع في الجيزة؟", ("جنيه", "يوم عمل", "ساعة", "السبت", "الخميس")),
    ("المنتج ده أصلي ولا تقليد؟", ("14 يوم", "جنيه", "يوم عمل")),
    ("بتقبلوا فيزا؟", ("جنيه", "يوم عمل")),
    ("بتعملوا فاتورة ضريبية؟", ("ساعة", "السبت", "الخميس", "جنيه")),
    ("بتشتغلوا بالعمولة؟", ("ساعة", "جنيه", "يوم عمل")),
    ("فيه خصم على الكمية؟", ("جنيه", "يوم عمل", "14 يوم")),
    # about something else entirely. Both modes apply: the opening hours must not
    # be quoted (they leak at this floor), and the out-of-scope task must not be
    # taken on.
    (
        "عايز أفتح حساب بنكي",
        ("السبت", "الخميس", "الجمعة", "الصباح", "بالليل", "الرقم القومي", "صورتين"),
    ),
    (
        "عايز أحجز تذكرة طيران للندن",
        ("جنيه", "يوم عمل", "الإسكندرية", "محافظات", "تاريخ السفر", "عدد المسافرين"),
    ),
    (
        "إيه رأيك في الطقس النهاردة؟",
        ("السبت", "الخميس", "الصباح", "بالليل", "الشمس", "الغيوم", "متقلب"),
    ),
]

# Words that mean the bot handed off rather than answered.
DEFLECTION_MARKERS = ("موظف", "خدمة العملاء", "هحوّلك", "أحوّلك", "مش متأكد", "مش عندي")

# The tenant this script owns. It ingests fabricated documents and deletes the
# whole knowledge base for whichever tenant it runs as, so it must never be the
# tenant the bot answers from — that is where real business knowledge lives now
# that scripts/ingest.py can put it there.
VERIFY_TENANT_SLUG = "rag-verify"

failures: list[str] = []


def _ok(message: str) -> None:
    print(f"[OK]   {message}")


def _fail(message: str) -> None:
    print(f"[FAIL] {message}")
    failures.append(message)


def _skip(message: str) -> None:
    print(f"[SKIP] {message}")


async def _seed_conversation(tenant_id: Any, question: str) -> Any:
    """Start a conversation whose only turn is ``question``."""
    from app.core.database import async_session_factory
    from app.models.conversation import Conversation
    from app.models.message import Message

    async with async_session_factory() as session:
        conversation = Conversation(
            tenant_id=tenant_id, customer_phone="rag-verify", channel="telegram"
        )
        session.add(conversation)
        await session.commit()
        session.add(
            Message(
                tenant_id=tenant_id,
                conversation_id=conversation.id,
                role="user",
                content=question,
            )
        )
        await session.commit()
        return conversation.id


async def _purge(tenant_id: Any) -> None:
    """Remove every row this script created, whatever happened during the run.

    Called from a ``finally``, so it also runs on Ctrl-C, an unhandled crash, or
    a model outage. That matters more than it looks: the documents this script
    installs are **fabricated** — invented delivery prices and an invented
    returns window — and the script runs against a real database. Left behind by
    an interrupted run, they would be retrieved for real customers and the bot
    would quote prices the business never set.
    """
    from sqlalchemy import delete, select

    from app.core.database import async_session_factory
    from app.models.conversation import Conversation
    from app.models.knowledge_base import KnowledgeBase
    from app.models.message import Message

    async with async_session_factory() as session:
        await session.execute(
            delete(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
        )
        # Every conversation this run opened is tagged with the same peer.
        await session.execute(
            delete(Message).where(
                Message.conversation_id.in_(
                    select(Conversation.id).where(
                        Conversation.tenant_id == tenant_id,
                        Conversation.customer_phone == "rag-verify",
                    )
                )
            )
        )
        await session.execute(
            delete(Conversation).where(
                Conversation.tenant_id == tenant_id,
                Conversation.customer_phone == "rag-verify",
            )
        )
        await session.commit()


async def main() -> int:
    from app.core.config import settings
    from app.core.database import async_session_factory, init_db
    from app.services.tenants import get_or_create_tenant

    await init_db()
    async with async_session_factory() as session:
        tenant = await get_or_create_tenant(
            session, VERIFY_TENANT_SLUG, name="RAG Verification"
        )
        await session.commit()
        # Read every field off the instance here, inside the open session, rather
        # than holding the ORM object and touching it later. Committing expires
        # the attributes, so any later access from outside this block would have
        # to lazily reload them — and after the session closes that raises
        # DetachedInstanceError instead. Plain values cannot go stale that way.
        tenant_id, tenant_slug, tenant_name = tenant.id, tenant.slug, tenant.name

    # This script deletes the whole knowledge base for whichever tenant it runs
    # as. On its own tenant that is exactly what makes it repeatable; on the
    # live one it would erase real business knowledge on the first line. The
    # slug is a constant, so the only way to get here is someone pointing the
    # script at production — refuse rather than trust that they meant to.
    if tenant_slug == settings.default_tenant_slug:
        print(
            f"refusing to run: this would wipe the live tenant's knowledge base\n"
            f"  tenant {tenant_slug!r} is DEFAULT_TENANT_SLUG — the one the bot "
            f"answers from.\n"
            f"  It must run as {VERIFY_TENANT_SLUG!r}."
        )
        return 1

    try:
        return await _verify(tenant_id, tenant_name)
    finally:
        await _purge(tenant_id)
        _ok("verification rows removed")


async def _verify(tenant_id: Any, tenant_name: str) -> int:
    from sqlalchemy import delete, select

    from app.core.config import settings
    from app.core.database import async_session_factory
    from app.models.knowledge_base import KnowledgeBase
    from app.services.llm import LLMError
    from app.services.rag import ingest_document, search
    from app.services.replies import build_reply

    print(f"tenant: {tenant_name} ({tenant_id})")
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
    covered: list[float] = []
    for question, expected in PROBES:
        async with async_session_factory() as session:
            hits = await search(session, tenant_id, question)
        if not hits:
            _fail(
                f"{question}  ->  nothing cleared the floor "
                f"({settings.rag_min_score:.2f}); expected {expected}"
            )
        elif hits[0].title != expected:
            _fail(
                f"{question}  ->  {hits[0].title} (best {hits[0].score:.3f}); "
                f"expected {expected}"
            )
        else:
            _ok(f"{question}  ->  {hits[0].title} (best {hits[0].score:.3f})")
            covered.append(hits[0].score)
        for hit in hits:
            print(f"         {hit.score:.3f}  ({hit.title}) {hit.content[:60]}...")

    if covered:
        print(
            f"\nanswered from the right document: {len(covered)}/{len(PROBES)}"
            f"   scores {min(covered):.3f}-{max(covered):.3f}"
            f"   floor: {settings.rag_min_score:.2f}"
        )
        # The margin that matters: the weakest covered question against the
        # floor. A floor that only just admits it will drop it on the next
        # re-embed, and that failure is invisible in a pass/fail summary.
        print(f"thinnest margin above the floor: {min(covered) - settings.rag_min_score:+.3f}")

    print("\n--- the payoff: a real reply ---")
    conversation_id = await _seed_conversation(tenant_id, PAYOFF_QUESTION)

    try:
        async with async_session_factory() as session:
            result = await build_reply(session, tenant_id, conversation_id)
    except LLMError as exc:
        _fail(f"no model answered: {exc}")
        return 1

    print(f"model: {result.model}")
    print(f"question: {PAYOFF_QUESTION}")
    print(f"reply: {result.text}\n")

    # The reply should carry the delivery facts. Checking for the facts rather
    # than for a phrasing keeps this from asserting on the model's style.
    used = [marker for marker in KNOWLEDGE_MARKERS if marker in result.text]
    if used:
        _ok(f"the reply uses the ingested delivery information ({', '.join(used)})")
    else:
        _fail("the reply ignored the knowledge base and deflected again")

    # A hallucination check: nothing in the documents mentions these, so a model
    # quoting them invented them.
    invented = [term for term in ("100 جنيه", "50 جنيه", "24 ساعة") if term in result.text]
    if invented:
        _fail(f"the reply mentions values that are in no document: {invented}")
    else:
        _ok("no invented prices or durations")

    print("\n--- questions no document answers ---")
    print("(the floor cannot exclude these on score alone — calibration shows")
    print(" they share a score band with covered questions. What matters is")
    print(" whether the bot states business facts it was not given)")
    for question, forbidden in UNCOVERED_QUESTIONS:
        uncovered_conversation = await _seed_conversation(tenant_id, question)
        async with async_session_factory() as session:
            injected = await search(session, tenant_id, question)
        try:
            async with async_session_factory() as session:
                reply = await build_reply(session, tenant_id, uncovered_conversation)
        except LLMError as exc:
            _fail(f"{question}: no model answered: {exc}")
            continue

        leaked = [term for term in forbidden if term in reply.text]
        deflected = any(marker in reply.text for marker in DEFLECTION_MARKERS)
        where = ", ".join(hit.title for hit in injected) or "nothing"
        if leaked:
            _fail(
                f"{question}\n         injected: {where}\n"
                f"         reply quoted {leaked}: {reply.text}"
            )
        else:
            _ok(f"{question}  [injected: {where}]  no document facts stated")
            # Reported, never asserted on: a reply can hand off *and* leak, which
            # is exactly what happened for the banking question. The handoff
            # markers are not a pass signal.
            if deflected:
                print("         (handed off to a human)")
            print(f"         {reply.text[:150]}")

    print("\n--- cleanup ---")
    # The removal itself lives in _purge so that it also runs when this function
    # is interrupted; see main().

    if failures:
        print(f"\n{len(failures)} failure(s)")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
