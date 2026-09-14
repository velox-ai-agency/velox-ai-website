"""Portal multi-tenant isolation, over HTTP.

This is the file that must fail if anyone ever makes a portal route learn the
caller from anywhere but the signed token. Tenant A's token must not be able
to read, edit, delete, or even confirm the existence of tenant B's data —
cross-tenant access is a 404, which denies existence rather than revealing it.
"""

from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import select
from app.core.database import async_session_factory

from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.portal.deps import TOKEN_COOKIE
from app.portal.tokens import ensure_portal_salt, issue_token
from app.services.documents import save_document
from tests.conftest import TEST_PEER, TEST_PORTAL_SECRET, seed_conversation


async def _make_document(tenant_id: UUID, title: str) -> UUID:
    """Publish a document for a tenant and return its id."""
    async with async_session_factory() as session:
        document = await save_document(
            session, tenant_id, title, f"# {title}\n\nمحتوى المستند.", status="published"
        )
        return document.id


async def test_documents_page_shows_only_own_tenant(
    client: AsyncClient, portal_token: str, other_tenant: tuple[UUID, str]
) -> None:
    other_id, _ = other_tenant
    await _make_document(_tenant_of(portal_token), "مستند العميل أ")
    await _make_document(other_id, "مستند العميل ب")

    response = await client.get(
        "/portal/documents", params={"token": portal_token}
    )
    assert response.status_code == 200
    assert "مستند العميل أ" in response.text
    assert "مستند العميل ب" not in response.text


def _tenant_of(token: str) -> UUID:
    """Recover the tenant id from a token issued by the portal_token fixture."""
    import base64

    payload = token.split(".")[0]
    decoded = base64.urlsafe_b64decode(
        (payload + "=" * (-len(payload) % 4)).encode("ascii")
    ).decode("utf-8")
    return UUID(decoded.split(".")[0])


async def test_other_tenants_document_is_404(
    client: AsyncClient, portal_token: str, other_tenant: tuple[UUID, str]
) -> None:
    other_id, _ = other_tenant
    document_id = await _make_document(other_id, "أسعار العيادة")

    response = await client.get(
        f"/portal/documents/{document_id}", params={"token": portal_token}
    )
    # 404, not 403: the portal does not confirm that the document exists.
    assert response.status_code == 404


async def test_other_tenants_document_cannot_be_saved_over(
    client: AsyncClient, portal_token: str, other_tenant: tuple[UUID, str]
) -> None:
    other_id, _ = other_tenant
    document_id = await _make_document(other_id, "أسعار العيادة")

    response = await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "document_id": str(document_id),
            "title": "مستند مغتصب",
            "content": "# مستند مغتصب\n\nمحتوى دخيل.",
            "action": "publish",
        },
    )
    assert response.status_code == 404

    # And nothing was written: the document is untouched, and the attacker's
    # tenant has no rows of it.
    async with async_session_factory() as session:
        document = await session.get(Document, document_id)
        assert document is not None
        assert document.title == "أسعار العيادة"
        mine = (
            await session.execute(
                select(Document).where(
                    Document.tenant_id == _tenant_of(portal_token)
                )
            )
        )
        assert mine.scalars().all() == []


async def test_other_tenants_document_cannot_be_deleted(
    client: AsyncClient, portal_token: str, other_tenant: tuple[UUID, str]
) -> None:
    other_id, _ = other_tenant
    document_id = await _make_document(other_id, "أسعار العيادة")

    response = await client.post(
        f"/portal/documents/{document_id}/delete", params={"token": portal_token}
    )
    assert response.status_code == 404

    async with async_session_factory() as session:
        assert await session.get(Document, document_id) is not None


async def test_other_tenants_conversation_is_404(
    client: AsyncClient, portal_token: str, other_tenant: tuple[UUID, str]
) -> None:
    other_id, _ = other_tenant
    conversation_id = await seed_conversation(
        other_id, ("user", "السلام عليكم"), ("assistant", "أهلاً بيك")
    )

    response = await client.get(
        f"/portal/conversations/{conversation_id}", params={"token": portal_token}
    )
    assert response.status_code == 404

    # The listing shows nothing of tenant B either.
    listing = await client.get(
        "/portal/conversations", params={"token": portal_token}
    )
    assert listing.status_code == 200
    assert TEST_PEER not in listing.text


async def test_no_token_is_rejected(
    client: AsyncClient, portal_token: str
) -> None:
    response = await client.get("/portal/documents")
    assert response.status_code == 403
    # One rejection page, whatever the reason — and it never names a tenant.
    assert "not valid" in response.text or "غير صالح" in response.text


async def test_tampered_token_is_rejected(
    client: AsyncClient, portal_token: str
) -> None:
    payload, signature = portal_token.split(".")
    flipped = ("0" if signature[0] != "0" else "1") + signature[1:]
    response = await client.get(
        "/portal/documents", params={"token": f"{payload}.{flipped}"}
    )
    assert response.status_code == 403


async def test_token_signed_by_a_foreign_secret_is_rejected(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    # A key an attacker would know. Named so it reads as a fixture rather than
    # as a credential — the point of the test is that this key is NOT ours.
    foreign = issue_token(
        tenant_id, "salt-salt-salt", secret_key="fake-attacker-signing-key-0123456789"
    )
    response = await client.get("/portal/documents", params={"token": foreign})
    assert response.status_code == 403


async def test_rotating_the_salt_revokes_old_links(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    # The owner's link works.
    ok = await client.get("/portal/documents", params={"token": portal_token})
    assert ok.status_code == 200

    # Rotate: the operator's lock-out action.
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_id)
        assert tenant is not None
        await ensure_portal_salt(session, tenant)
        assert tenant.portal_salt
        tenant.portal_salt = "rotated-rotated-rotated"
        await session.commit()

    dead = await client.get("/portal/documents", params={"token": portal_token})
    assert dead.status_code == 403


async def test_language_cookie_cannot_influence_tenant_resolution(
    client: AsyncClient, portal_token: str
) -> None:
    # A cookie is ambient state; the tenant comes from the token alone. The
    # lang cookie is the only other cookie the portal sets, so prove it stays
    # cosmetic: same tenant, different copy.
    await _make_document(_tenant_of(portal_token), "مستند العميل أ")
    client.cookies.set("velox_portal_lang", "en")
    response = await client.get(
        "/portal/documents", params={"token": portal_token}
    )
    assert response.status_code == 200
    assert "مستند العميل أ" in response.text


async def test_cookie_authentication_works_after_first_entry(
    client: AsyncClient, portal_token: str
) -> None:
    entry = await client.get("/portal", params={"token": portal_token})
    assert entry.status_code == 303
    assert entry.headers["location"] == "/portal/documents"
    set_cookie = entry.headers.get("set-cookie", "")
    assert TOKEN_COOKIE in set_cookie

    # The entry response set the cookie on the shared client; a follow-up
    # request without the query token must still authenticate.
    client.cookies.set(TOKEN_COOKIE, portal_token)
    response = await client.get("/portal/documents")
    assert response.status_code == 200


async def test_deactivated_tenant_is_rejected(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_id)
        assert tenant is not None
        tenant.is_active = False
        await session.commit()

    response = await client.get("/portal/documents", params={"token": portal_token})
    assert response.status_code == 403
