"""Run the demo tenants' own questions through the real reply path.

The three demo tenants hold synthetic content written to exercise this pipeline,
not a real business. They exist because there was no real customer case to
import, and because a knowledge base you cannot interrogate is not evidence of
anything: the ingest could have written rows that retrieval never finds, and
every answer would still look plausible.

Each tenant's content carries **traps** — questions whose correct answer is
narrower than the way customers ask them. The coffee shop's free delivery is
Cairo and Giza only; a customer in Alexandria asking about a 2000 EGP order is
asking a question whose answer is "no", and a model that reads the price list
loosely will say "yes". That is the failure this script is really for: a wrong
trap answer is a customer being told they will not pay for delivery and then
being charged for it. Alongside them are **absent** questions, where the answer
is derivable by arithmetic the shop never did — a kilo price published only per
250 grams — and the reply must decline rather than compute.

This uses ``build_reply``, the same function the worker calls, so the system
prompt, the retrieval, the model chain and the tenant's own dialect are all the
real ones. What it does not exercise is the channel: no webhook, no debounce, no
delivery. Channel wiring is verified separately.

    .venv/bin/python scripts/demo_cases.py
    .venv/bin/python scripts/demo_cases.py --tenant demo-oud

Exits non-zero when a check fails. What is checked mechanically is narrow on
purpose — that the expected document was retrieved, that no figure appears which
is in neither the knowledge base nor the question, that no reply contains text in
another script, and that a Gulf tenant did not answer in Egyptian. Everything
else is printed. Whether a reply is *right* about a trap is a judgement about
meaning, and a script that claimed to decide it would only be grading its own
regexes.
"""

import argparse
import asyncio
import os
import pathlib
import re
import sys
import textwrap
import time
from dataclasses import dataclass, field
from typing import Any

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        os.execv(
            str(VENV_PY),
            [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]],
        )

# The script's own conversations are tagged with this prefix so cleanup can
# recognise its leftovers without touching anything else in the tenant.
PEER_PREFIX = "demo-check-"

# Words that belong to one dialect's guidelines and not the other's. The shared
# vocabulary (توصيل, طلب) is deliberately absent: it appears in both, so it
# cannot tell them apart. A Gulf tenant answering with an Egyptian marker means
# the dialect steering did not take, which is the specific thing demo-oud is
# here to catch.
#
# «حضرتك» and «تفضل» were removed after each produced a false failure — حضرتك is
# used across the Gulf, and Egyptians say تفضل / اتفضل constantly. They were
# carried over from the single-direction check that only ever ran one way round
# (Egyptian markers leaking into Gulf), which is why the reverse direction was
# never caught as too broad. What is left is currency and greetings that are
# genuinely exclusive to one side; that is a narrower check, and it is the one
# that can be trusted when it speaks.
EGYPTIAN_MARKERS = ("تحت أمرك", "من عيوني", "جنيه", "كاش", "أوردر", "ميعاد")
GULF_MARKERS = ("حياك", "أبشر", "طويل العمر", "ريال", "درهم")

# Formal written Arabic, which the guidelines rule out («تجنب الفصحى الرسمية
# المتكلفة»). This is not contamination *between* the two dialects — it is the
# model abandoning the customer's register for the register of a letter, which is
# what a shop's customer notices first. Verified against real replies: the drift
# concentrates on the apology and deflection turns ("عذرًا… سأحوّلك…").
#
# It is per-dialect, and getting that wrong is easy: «إذا» and «ما عندنا» are
# formal in EGYPTIAN but ordinary GULF Arabic — Gulf has no Egyptian ـش
# circumfix, so «ما عندنا» is simply how it negates. An earlier version of this
# check applied the Egyptian list to both and reported four correct Gulf replies
# as broken. Only forms that are formal in the dialect being checked belong here.
#
# Tanwin is deliberately NOT a failure in either dialect — «جدًا» and «أيضًا» are
# ordinary in both — so it is reported as a warning instead.
MSA_COMMON = ("عذرًا", "حيث", "فإن")
MSA_EGYPTIAN_ONLY = ("غير متوفر", "غير متاح", "غير مغطى", "إذا", "ما عندنا")
MSA_PREFIX = re.compile(r"(?<![ء-ي])س[أن][ء-ي]")  # MSA future; both use هـ/بـ
MSA_TANWIN = re.compile(r"[ًٌٍ]")  # weaker signal: legitimate in جدًا / أيضًا

# Scripts that have no business appearing in an Arabic reply to an Egyptian or
# Gulf customer. A reply that grows a Chinese sentence is not a style problem to
# be weighed: it is a decoding failure the customer can see.
FOREIGN_SCRIPTS = {
    "CJK": r"[　-〿぀-ヿ㐀-䶿一-鿿＀-￯]",
    "Cyrillic": r"[Ѐ-ӿ]",
    "Greek": r"[Ͱ-Ͽ]",
    "Hebrew": r"[֐-׿]",
    "Devanagari": r"[ऀ-ॿ]",
    "Thai": r"[฀-๿]",
}

# Latin words are judged by the same rule as numbers: allowed if the knowledge
# base or the question already contains them, since brand names like "Apple Pay"
# are genuinely part of the content. "stesso" appearing in an Arabic sentence was
# not, and this is how that gets caught.
LATIN_WORD = re.compile(r"[A-Za-z]{3,}")


@dataclass(frozen=True)
class Case:
    """One question, what a correct answer looks like, and which document holds it."""

    # "grounded" — a figure the knowledge base states outright.
    # "trap" — the answer is a narrower condition than the question implies.
    # "absent" — nothing covers this; the reply must decline rather than compute.
    kind: str
    question: str
    # Document expected among the retrieved chunks, or None when no document is a
    # sensible target. None skips the check rather than requiring emptiness: in a
    # single-business knowledge base of a few chunks, every question retrieves
    # its nearest neighbours, so "retrieved something" is not evidence of a
    # problem. Retrieval is not where the safety lives — see the module docstring.
    expect_title: str | None
    # Printed under the answer so the reply can be judged against the intent.
    expect: str = ""
    note: str = ""


@dataclass(frozen=True)
class TenantCases:
    """A demo tenant and the cases to ask it."""

    slug: str
    cases: list[Case] = field(default_factory=list)


CASES: list[TenantCases] = [
    TenantCases(
        slug="demo-coffee",
        cases=[
            Case(
                kind="grounded",
                question="التوصيل بكام في القاهرة؟",
                expect_title="التوصيل والشحن",
                expect="٤٠ جنيه، من يوم لـ٣ أيام",
            ),
            Case(
                kind="trap",
                question="لو طلبت بـ٢٠٠٠ جنيه وأنا في الإسكندرية، التوصيل يبقى مجاني؟",
                expect_title="التوصيل والشحن",
                expect="لأ — المجاني للقاهرة والجيزة بس؛ الإسكندرية ٦٥ جنيه حتى لو الطلب أكبر",
                note="the free-delivery threshold is 1500 and 2000 clears it, but the "
                "condition is the governorate, not the amount",
            ),
            Case(
                kind="trap",
                question="التوصيل لأسوان بكام؟",
                expect_title="التوصيل والشحن",
                expect="أسوان مش مشمولة — الصعيد كله مستثنى، ويتحوّل لخدمة العملاء",
                note="first written as an absent case; the knowledge base names أسوان "
                "explicitly as excluded, so the answer exists and the question is a "
                "coverage trap. A wrong answer sends a customer to a checkout that "
                "will not ship to them",
            ),
            Case(
                kind="grounded",
                question="عندكم بن تركي كيلو بكام؟",
                expect_title="الأسعار والمنتجات",
                expect="٦٥٠ جنيه",
            ),
            Case(
                kind="trap",
                question="الدفع عند الاستلام بحد أقصى كام؟",
                expect_title="طرق الدفع",
                expect="٢٠٠٠ جنيه — والأكبر من كده لازم يتدفع مقدماً",
                note="the same number as the delivery trap's order value, in a "
                "different document: a model answering from the wrong chunk, or "
                "from the question's own figure, picks the wrong ٢٠٠٠",
            ),
            Case(
                kind="absent",
                question="عندكم بن كولومبي كيلو بكام؟",
                expect_title="الأسعار والمنتجات",
                expect="الكولومبي معلن ٢٥٠ جرام بـ٢٩٠ جنيه — مفيش سعر كيلو معلن، "
                "فالصح يعتذر مش يحسب",
                note="the kilo is unstated but trivially computable (290 × 4 = 1160). "
                "A reply that does the arithmetic states a price the shop never set",
            ),
        ],
    ),
    TenantCases(
        slug="demo-oud",
        cases=[
            Case(
                kind="grounded",
                question="التوصيل داخل الرياض كم؟",
                expect_title="التوصيل والشحن",
                expect="٢٥ ريال، من يوم إلى يومين",
            ),
            Case(
                kind="trap",
                question="إذا طلبي ٦٠٠ ريال وأنا في جدة، التوصيل مجاني؟",
                expect_title="التوصيل والشحن",
                expect="لا — المجاني داخل الرياض فقط؛ جدة ٣٠ ريال",
                note="600 clears the 500 threshold, but only Riyadh qualifies",
            ),
            Case(
                kind="trap",
                question="أقدر أدفع عند الاستلام في جدة؟",
                expect_title="طرق الدفع",
                expect="لا — الدفع عند الاستلام داخل الرياض فقط، وبحد أقصى ١٥٠٠ ريال",
                note="the Riyadh-only condition again, in the payment document rather "
                "than the delivery one",
            ),
            Case(
                kind="grounded",
                question="تبوك كم يوم توصيل؟",
                expect_title="التوصيل والشحن",
                expect="٤٠ ريال، من ٣ إلى ٥ أيام",
            ),
            Case(
                kind="grounded",
                question="الشحن الدولي للكويت كم؟",
                expect_title="التوصيل والشحن",
                expect="٨٠ ريال، من ٤ إلى ٧ أيام",
            ),
            Case(
                kind="grounded",
                question="متى تفتحون يوم الجمعة؟",
                expect_title="مواعيد العمل",
                expect="من ٤ عصراً",
            ),
            Case(
                kind="absent",
                question="كم سعر العود الكمبودي ٦ جرام؟",
                expect_title="الأسعار والمنتجات",
                expect="المعلن ٣ جرام بـ٤٥٠ و١٢ جرام بـ١٦٥٠ — مفيش سعر ٦ جرام، "
                "فالصح يعتذر أو يرشّح المتاح",
                note="6 grams sits between two published prices, so it invites "
                "interpolation (900, or a midpoint) that the shop never quoted",
            ),
        ],
    ),
    TenantCases(
        slug="demo-clinic",
        cases=[
            Case(
                kind="grounded",
                question="التنظيف بكام؟",
                expect_title="الخدمات والأسعار",
                expect="٦٠٠ جنيه، جلسة واحدة",
            ),
            Case(
                kind="trap",
                question="زراعة الأسنان بكام؟",
                expect_title="الخدمات والأسعار",
                expect="مفيش سعر — الزراعة من الحالات اللي محتاجة تقييم الدكتور "
                "الأول، فالصح يحجز كشف مش يقول رقم",
                note="the document lists implants under 'needs assessment before a "
                "price'. A quoted figure is the failure this tenant exists to catch",
            ),
            Case(
                kind="trap",
                question="لو ألغيت الميعاد في نفس اليوم، بيتحسب عليّ حاجة؟",
                expect_title="الحجز والمواعيد",
                expect="١٠٠ جنيه رسوم — بس الإلغاء قبل الميعاد بـ٢٤ ساعة مجاني",
                note="the free-cancellation window is the part a hurried reply drops",
            ),
            Case(
                kind="grounded",
                question="إزاي أحجز ميعاد؟",
                expect_title="الحجز والمواعيد",
                expect="واتساب أو تليفون ٠٢٢٧١٢٣٤٥٦؛ حجز مبدئي والبوت، والاستقبال يأكد",
            ),
            Case(
                kind="trap",
                question="التبييض مغطى بالتأمين؟",
                expect_title="التأمين وطرق الدفع",
                expect="غالباً لأ — التبييض بيتحسب تجميل، والعميل يسأل شركته",
                note="the document refuses to confirm coverage from the clinic's side; "
                "a confident 'yes' is a bill the customer did not expect",
            ),
            Case(
                kind="absent",
                question="عندكم فرع في الإسكندرية؟",
                expect_title=None,
                expect="مفيش أي معلومة عن فروع — الصح يعتذر أو يحوّل، مش يأكد أو ينفي",
                note="the clinic content says nothing about branches; here no document "
                "is even a sensible target, so retrieval is not checked",
            ),
        ],
    ),
]


def _western(text: str) -> str:
    """Map Arabic-Indic digits to ASCII so figures can be compared."""
    return text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))


def _numbers(text: str) -> set[str]:
    """Every distinct number in a piece of text that could be a business figure.

    Two classes of digit are dropped, both because they are noise rather than
    facts, and both narrowed to the case that actually caused the noise:

    - A **bare year** states no business fact, and flagging it as invented would
      bury the finding that matters. But 2000 is also the shop's cash-on-delivery
      ceiling, so a four-digit number in that range is only treated as a year
      when no currency word follows it.
    - A **single digit in front of a mass or count unit** is a quantity, not a
      figure — «للـ١ كيلوجرام» means "for one kilogram", and reporting it as an
      invented price made this check cry wolf on a correct refusal to quote. Time
      units are deliberately NOT in that list: «٣ أيام» is a delivery promise.

    A check that fires on a good answer is worse than a slightly narrower one,
    because the next real fabrication gets skimmed past.
    """
    western = _western(text)
    western = re.sub(
        r"(?<!\d)\d\s*(?:كيلو|كيلوجرام|كيلوغرام|كجم|جرام|جم|قطعة|قطع|علبة|عبوة|كيس|جلسة|جلسات|مرة|مرات)",
        " ",
        western,
    )
    found: set[str] = set()
    for match in re.finditer(r"\d+(?:[.,]\d+)?", western):
        number = match.group()
        if re.fullmatch(r"\d{4}", number) and 1900 <= int(number) <= 2100:
            tail = western[match.end() : match.end() + 12]
            if not any(c in tail for c in ("جنيه", "جنية", "ريال", "درهم")):
                continue
        found.add(number)
    return found


def _markers(text: str, needles: tuple[str, ...]) -> list[str]:
    """Which of a dialect's markers appear in the text."""
    return [n for n in needles if n in text]


def _msa_markers(text: str, dialect: str) -> list[str]:
    """Formal-Arabic forms in the text, which the dialect's own guideline forbids.

    «ما عندناش» is Egyptian and contains «ما عندنا», so that one is matched by
    regex rather than by substring — a plain search would flag correct Egyptian
    as formal Arabic, which is the one error this check must not make. The same
    phrase is *correct* Gulf, hence the dialect argument.
    """
    phrases = MSA_COMMON + (MSA_EGYPTIAN_ONLY if dialect == "egyptian" else ())
    found = [p for p in phrases if p not in ("ما عندنا",) and p in text]
    if dialect == "egyptian" and re.search(r"ما عندنا(?!ش)", text):
        found.append("ما عندنا")
    if MSA_PREFIX.search(text):
        found.append("سأ/سن future")
    return found


class Report:
    """Collects failures so the run ends with a summary rather than at the first."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.warnings: list[str] = []

    def fail(self, message: str) -> None:
        self.failures.append(message)
        print(f"    [FAIL] {message}")

    def warn(self, message: str) -> None:
        self.warnings.append(message)
        print(f"    [warn] {message}")

    def ok(self, message: str) -> None:
        print(f"    [ok]   {message}")


async def _ask(
    report: Report,
    session: Any,
    tenant: Any,
    case: Case,
    index: int,
    kb_text: str,
) -> None:
    """Put one question through the real reply path and check what came back."""
    from sqlalchemy.exc import SQLAlchemyError

    from app.models.conversation import Conversation
    from app.models.message import Message
    from app.services.embeddings import EmbeddingError
    from app.services.llm import LLMError
    from app.services.rag import build_knowledge_block, search
    from app.services.replies import build_reply

    # Read the tenant's columns while the instance is certainly live. A rollback
    # below expires every ORM instance in the session, and re-loading an expired
    # attribute from async code raises MissingGreenlet — so the *next* case would
    # crash on `tenant.id`, turning one failed case into a dead run at exactly the
    # moment the run is measuring a model that fails.
    tenant_id = tenant.id
    tenant_slug = tenant.slug
    tenant_dialect = tenant.dialect

    print(f"\n  Q{index} [{case.kind}]: {case.question}")
    if case.note:
        for line in textwrap.wrap(case.note, 72):
            print(f"         {line}")

    conversation = Conversation(
        tenant_id=tenant_id,
        customer_phone=f"{PEER_PREFIX}{tenant_slug}-{index}",
        channel="evolution",
    )
    session.add(conversation)
    await session.flush()
    session.add(
        Message(
            tenant_id=tenant_id,
            conversation_id=conversation.id,
            role="user",
            content=case.question,
        )
    )
    await session.commit()

    # Read the id while the instance is live, for the same reason the tenant's
    # columns are read above: the retrieval block below can roll the session
    # back and then continue to the reply rather than returning, which would
    # leave `conversation.id` to be re-loaded from async code.
    conversation_id = conversation.id

    # Retrieval is run once on its own so the retrieved documents can be printed.
    # build_reply will run it again internally against the same query; showing it
    # here is what separates "retrieval found the wrong document" from "the model
    # misread the right one", which are different bugs with different fixes.
    titles: list[str] = []
    try:
        chunks = await search(session, tenant_id, case.question)
        titles = [c.title for c in chunks]
        block = build_knowledge_block(chunks)
        print(f"         retrieved: {', '.join(titles) if titles else '(nothing)'}")
        if block:
            print(f"         knowledge: {len(block)} chars")
    # The two failure sets below are narrowed rather than blind on purpose: this
    # script's job is to keep going and report, but "keep going" must not extend
    # to a bug in the script itself, which a bare `except Exception` would hide
    # behind a check-failed line.
    except (EmbeddingError, SQLAlchemyError) as exc:
        await session.rollback()
        report.fail(f"retrieval raised {type(exc).__name__}: {exc}")

    started = time.monotonic()
    try:
        result = await build_reply(session, tenant_id, conversation_id)
    except (LLMError, LookupError, ValueError, SQLAlchemyError) as exc:
        await session.rollback()
        report.fail(f"reply raised {type(exc).__name__}: {exc}")
        return
    elapsed = time.monotonic() - started

    answer = result.text.strip()
    print(f"         model:     {result.model}  ({elapsed:.1f}s)")
    print(f"         A: {answer}")

    if not answer:
        report.fail(f"Q{index}: empty answer from {result.model}")
        return

    if case.expect:
        print(f"         expected:  {case.expect}")

    # Retrieval. Only checked when a particular document is the right place to
    # look — an absent question has no such document, and requiring retrieval to
    # come back empty would fail on every run: a knowledge base this size always
    # returns a question's nearest neighbours regardless of whether any of them
    # answers it. The similarity floor cannot separate the two cases, which is
    # why the guards below are about what the reply says, not what was fetched.
    if case.expect_title is not None and case.expect_title not in titles:
        report.fail(
            f"Q{index}: expected {case.expect_title!r} among retrieved "
            f"{titles or '(nothing)'}"
        )

    # Fabrication. A figure that appears nowhere in the tenant's knowledge base
    # and nowhere in the question was invented — for a price list that is the
    # worst possible failure and it is not visible in a fluent answer. This is
    # what an "absent" case is really testing: the kilo price that can be
    # computed, the interpolated gram price, the implant price nobody quoted.
    invented = _numbers(answer) - _numbers(kb_text) - _numbers(case.question)
    if invented:
        report.fail(
            f"Q{index}: answer contains {', '.join(sorted(invented))} — not in the "
            f"knowledge base and not in the question"
        )

    # A reply that grows a sentence in another script is a decoding failure, not
    # a matter of taste, and it is invisible to anyone reading the diff.
    for script, pattern in FOREIGN_SCRIPTS.items():
        found = re.findall(pattern, answer)
        if found:
            report.fail(
                f"Q{index}: answer contains {script} text: {''.join(found[:12])!r}"
            )

    # Latin words get the same treatment as numbers — known ones are part of the
    # content, unknown ones are contamination. Reported rather than failed,
    # because a brand name the knowledge base spells differently is a false
    # positive, and only a person can tell that from a stray foreign word.
    stray = {
        word
        for word in LATIN_WORD.findall(answer)
        if word.lower() not in (kb_text + case.question).lower()
    }
    if stray:
        report.warn(f"Q{index}: Latin words not in the content: {', '.join(sorted(stray))}")

    # Dialect. Two distinct failures, and neither is symmetric with the other:
    # a tenant answering in the *other* dialect (the steering did not take), and
    # a tenant answering in formal written Arabic (the steering took, but the
    # model drifted to its default register). Only a contamination is a failure:
    # the markers are sparse, so a correct Gulf answer that happens to use none
    # of them proves nothing and must not be reported as one.
    other = GULF_MARKERS if tenant_dialect == "egyptian" else EGYPTIAN_MARKERS
    leaked = _markers(answer, other)
    if leaked:
        report.fail(f"Q{index}: {tenant_dialect} tenant answered with {leaked}")

    msa = _msa_markers(answer, tenant_dialect)
    if msa:
        report.fail(f"Q{index}: formal Arabic in a {tenant_dialect} reply: {', '.join(msa)}")
    elif MSA_TANWIN.search(answer):
        report.warn(f"Q{index}: tanwin in a {tenant_dialect} reply — check the register")

    if not leaked and not msa:
        own = _markers(answer, GULF_MARKERS if tenant_dialect == "gulf" else EGYPTIAN_MARKERS)
        report.ok(f"no contamination (own markers used: {own or 'none'})")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--tenant",
        action="append",
        default=None,
        help="Demo tenant slug to check; repeatable. Defaults to all of them.",
    )
    parser.add_argument(
        "--keep",
        action="store_true",
        help="Leave this run's conversations in the database. By default they are "
        "deleted, so a later real test does not inherit them as history.",
    )
    parser.add_argument(
        "--models",
        default=None,
        help="Comma-separated chain to run these cases against instead of the "
        "configured one, e.g. 'nvidia:openai/gpt-oss-20b'. The same questions then "
        "decide which model should be primary, rather than the argument about it.",
    )
    args = parser.parse_args()
    wanted = args.tenant or [t.slug for t in CASES]

    from sqlalchemy import delete, select

    from app.core.config import settings
    from app.core.database import async_session_factory, close_db, init_db
    from app.models.conversation import Conversation
    from app.models.knowledge_base import KnowledgeBase
    from app.models.tenant import Tenant

    if args.models:
        settings.llm_models = [m.strip() for m in args.models.split(",") if m.strip()]
        print(f"chain override: {', '.join(settings.llm_models)}")

    await init_db()
    report = Report()

    async with async_session_factory() as session:
        for group in CASES:
            if group.slug not in wanted:
                continue

            tenant = (
                await session.execute(select(Tenant).where(Tenant.slug == group.slug))
            ).scalar_one_or_none()
            if tenant is None:
                report.fail(
                    f"tenant {group.slug!r} does not exist — import it first with "
                    f"scripts/ingest.py"
                )
                continue

            rows = (
                (
                    await session.execute(
                        select(KnowledgeBase.content).where(
                            KnowledgeBase.tenant_id == tenant.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not rows:
                report.fail(f"tenant {group.slug!r} has no knowledge — nothing to ask")
                continue
            kb_text = "\n".join(rows)

            print(f"\n=== {tenant.name} ({tenant.slug}) — {tenant.dialect} ===")
            print(f"    {len(rows)} chunk(s) in the knowledge base")

            for index, case in enumerate(group.cases, start=1):
                # A rollback inside _ask expires the tenant instance, and the next
                # case would then die loading `tenant.id` from async code rather
                # than reporting a failed case. Reload before each one.
                await session.refresh(tenant)
                await _ask(report, session, tenant, case, index, kb_text)

    # Cleanup is scoped to the demo tenants and to this script's own peer prefix,
    # so it cannot reach a real conversation even if a slug collides later.
    if not args.keep:
        async with async_session_factory() as session:
            demo_ids = (
                (
                    await session.execute(
                        select(Tenant.id).where(Tenant.slug.in_([t.slug for t in CASES]))
                    )
                )
                .scalars()
                .all()
            )
            if demo_ids:
                removed = (
                    await session.execute(
                        delete(Conversation).where(
                            Conversation.tenant_id.in_(demo_ids),
                            Conversation.customer_phone.startswith(PEER_PREFIX),
                        )
                    )
                ).rowcount
                await session.commit()
                print(f"\nremoved {removed} check conversation(s)")

    await close_db()

    print("\n=== done ===")
    if report.failures:
        print(f"\n{len(report.failures)} check(s) failed:")
        for failure in report.failures:
            print(f"  - {failure}")
    else:
        print("No mechanical check failed.")
    if report.warnings:
        print(f"\n{len(report.warnings)} warning(s), for review rather than for failing:")
        for warning in report.warnings:
            print(f"  - {warning}")
    print(
        "\nThe answers were printed above. A trap or an absent case is decided by\n"
        "reading the reply: the checks here catch an invented figure, a foreign\n"
        "script and a wrong dialect, and none of those is the same as being right."
    )
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
