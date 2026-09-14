"""The portal's test-your-bot box.

Two properties matter most: a preview must never write a Conversation or a
Message (the owner's test question must not appear in the customer
conversation list), and the answer must come with its sources, so a wrong
answer points at the document to fix.
"""

from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from app.core.database import async_session_factory

from app.core.config import settings
from app.models.conversation import Conversation
from app.models.message import Message
from app.services.documents import save_document
from tests.conftest import FAKE_REPLY


def _tenant_of(token: str) -> UUID:
    import base64

    payload = token.split(".")[0]
    decoded = base64.urlsafe_b64decode(
        (payload + "=" * (-len(payload) % 4)).encode("ascii")
    ).decode("utf-8")
    return UUID(decoded.split(".")[0])


async def _counts(tenant_id: UUID) -> tuple[int, int]:
    async with async_session_factory() as session:
        conversations = (
            await session.execute(
                select(func.count())
                .select_from(Conversation)
                .where(Conversation.tenant_id == tenant_id)
            )
        ).scalar_one()
        messages = (
            await session.execute(
                select(func.count())
                .select_from(Message)
                .where(Message.tenant_id == tenant_id)
            )
        ).scalar_one()
    return conversations, messages


async def test_preview_writes_nothing(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    before = await _counts(tenant_id)

    response = await client.post(
        "/portal/test",
        params={"token": portal_token},
        data={"question": "التنظيف بكام؟"},
    )
    assert response.status_code == 200
    assert FAKE_REPLY in response.text

    after = await _counts(tenant_id)
    assert after == before


async def test_preview_names_its_sources(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    async with async_session_factory() as session:
        await save_document(
            session,
            tenant_id,
            "الخدمات والأسعار",
            "# الخدمات والأسعار\n\nالتنظيف: ٦٠٠ جنيه.",
            status="published",
        )

    response = await client.post(
        "/portal/test",
        params={"token": portal_token},
        data={"question": "التنظيف بكام؟"},
    )
    assert response.status_code == 200
    # The stubbed embeddings put the stored chunk and the query on the same
    # axis, so retrieval always clears the floor — the assertion is that the
    # page names where the answer came from.
    assert "الخدمات والأسعار" in response.text


async def test_preview_without_knowledge_says_so(
    client: AsyncClient, portal_token: str
) -> None:
    response = await client.post(
        "/portal/test",
        params={"token": portal_token},
        data={"question": "عندكم فرع في الإسكندرية؟"},
    )
    assert response.status_code == 200
    # The answer still comes back (from the stubbed model), but the page
    # states that no document backed it.
    assert FAKE_REPLY in response.text
    assert "البوت ملقاش معلومة عن السؤال ده" in response.text


async def test_preview_is_rate_limited(
    client: AsyncClient, portal_token: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "portal_test_rate_limit_per_hour", 2)

    for _ in range(2):
        response = await client.post(
            "/portal/test",
            params={"token": portal_token},
            data={"question": "التنظيف بكام؟"},
        )
        assert response.status_code == 200
        assert "جرّبت كتير" not in response.text

    third = await client.post(
        "/portal/test",
        params={"token": portal_token},
        data={"question": "التنظيف بكام؟"},
    )
    assert third.status_code == 200
    assert "جرّبت كتير" in third.text


async def test_conversations_page_lists_real_conversations(
    client: AsyncClient, portal_token: str
) -> None:
    from tests.conftest import TEST_PEER, seed_conversation

    tenant_id = _tenant_of(portal_token)
    await seed_conversation(
        tenant_id, ("user", "التوصيل بكام؟"), ("assistant", "٣٥ جنيه.")
    )

    response = await client.get(
        "/portal/conversations", params={"token": portal_token}
    )
    assert response.status_code == 200

    # The peer is masked: the middle of the number never reaches the page,
    # because this screen answers "what did the bot say", not "who to contact".
    assert TEST_PEER not in response.text
    assert TEST_PEER[:2] in response.text  # head survives masking


async def test_conversation_detail_shows_messages_masked(
    client: AsyncClient, portal_token: str
) -> None:
    from tests.conftest import TEST_PEER, seed_conversation

    tenant_id = _tenant_of(portal_token)
    conversation_id = await seed_conversation(
        tenant_id, ("user", "التوصيل بكام؟"), ("assistant", "٣٥ جنيه.")
    )

    response = await client.get(
        f"/portal/conversations/{conversation_id}", params={"token": portal_token}
    )
    assert response.status_code == 200
    assert "التوصيل بكام؟" in response.text
    assert "٣٥ جنيه" in response.text
    # Full peer never shown.
    assert TEST_PEER not in response.text
