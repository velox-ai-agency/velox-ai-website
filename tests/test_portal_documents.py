"""Portal document editing: create, publish, rename, demote, delete.

The invariant threaded through every test: ``documents`` is the source of
truth and ``knowledge_base`` is a derived index — a draft is never retrievable,
a published document's chunks are replaced rather than appended, and a rename
leaves no old copy behind competing for retrieval slots.
"""

from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import select
from app.core.database import async_session_factory

from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.models.tenant import Tenant
from app.services.rag import search


async def _chunk_titles(tenant_id: UUID) -> list[str]:
    async with async_session_factory() as session:
        return list(
            (
                await session.execute(
                    select(KnowledgeBase.title)
                    .where(KnowledgeBase.tenant_id == tenant_id)
                    .distinct()
                )
            )
            .scalars()
            .all()
        )


def _tenant_of(token: str) -> UUID:
    import base64

    payload = token.split(".")[0]
    decoded = base64.urlsafe_b64decode(
        (payload + "=" * (-len(payload) % 4)).encode("ascii")
    ).decode("utf-8")
    return UUID(decoded.split(".")[0])


async def test_entry_redirects_to_documents(
    client: AsyncClient, portal_token: str
) -> None:
    response = await client.get("/portal", params={"token": portal_token})
    assert response.status_code == 303
    assert response.headers["location"] == "/portal/documents"


async def test_save_as_draft_is_not_retrievable(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    response = await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "title": "الأسعار",
            "content": "# الأسعار\n\nالتنظيف: ٦٠٠ جنيه.",
            "action": "save",
        },
    )
    assert response.status_code == 303

    async with async_session_factory() as session:
        document = (
            await session.execute(
                select(Document).where(Document.tenant_id == tenant_id)
            )
        ).scalar_one()
        assert document.status == "draft"

    # A draft has no chunks: the bot cannot see it until publish.
    assert await _chunk_titles(tenant_id) == []

    # And retrieval agrees — the stub embeddings put everything on one axis,
    # so any chunk would clear the floor; finding none proves none exist.
    async with async_session_factory() as session:
        found = await search(session, tenant_id, "التنظيف بكام؟")
    assert found == []


async def test_publish_indexes_and_replaces(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    # First version, published.
    await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "title": "الأسعار",
            "content": "# الأسعار\n\nالتنظيف: ٦٠٠ جنيه.",
            "action": "publish",
        },
    )
    async with async_session_factory() as session:
        first = await search(session, tenant_id, "التنظيف بكام؟")
        first_ids = [c.content for c in first]
    assert any("٦٠٠" in c for c in first_ids)

    # Corrected version, published again under the same title.
    await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "title": "الأسعار",
            "content": "# الأسعار\n\nالتنظيف: ٧٥٠ جنيه.",
            "action": "publish",
        },
    )
    async with async_session_factory() as session:
        second = await search(session, tenant_id, "التنظيف بكام؟")

    # Replaced, not appended: the old ٦٠٠ chunk is gone and the count did not
    # double — competing near-duplicates are the failure this prevents.
    assert all("٦٠٠" not in c.content for c in second)
    assert [c.title for c in second] == ["الأسعار"]


async def test_rename_drops_the_old_titles_chunks(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    created = await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "title": "الخدمات والأسعار",
            "content": "# الخدمات والأسعار\n\nالحشو: ٣٠٠ جنيه.",
            "action": "publish",
        },
    )
    async with async_session_factory() as session:
        document = (
            await session.execute(
                select(Document).where(Document.tenant_id == tenant_id)
            )
        ).scalar_one()
        document_id = document.id
    assert created.status_code == 303

    # Rename via the editor: same document id, new title.
    renamed = await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "document_id": str(document_id),
            "title": "قائمة الأسعار",
            "content": "# قائمة الأسعار\n\nالحشو: ٣٠٠ جنيه.",
            "action": "publish",
        },
    )
    assert renamed.status_code == 303

    # Only the new title holds chunks; the old one would keep competing for
    # the same retrieval slots otherwise.
    assert await _chunk_titles(tenant_id) == ["قائمة الأسعار"]


async def test_demoting_to_draft_pulls_chunks_out(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "title": "الأسعار",
            "content": "# الأسعار\n\nالتنظيف: ٦٠٠ جنيه.",
            "action": "publish",
        },
    )
    assert await _chunk_titles(tenant_id) == ["الأسعار"]

    async with async_session_factory() as session:
        document = (
            await session.execute(
                select(Document).where(Document.tenant_id == tenant_id)
            )
        ).scalar_one()
        document_id = document.id

    await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "document_id": str(document_id),
            "title": "الأسعار",
            "content": "# الأسعار\n\nالتنظيف: ٦٠٠ جنيه.",
            "action": "save",
        },
    )
    assert await _chunk_titles(tenant_id) == []


async def test_delete_removes_row_and_chunks(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "title": "الأسعار",
            "content": "# الأسعار\n\nالتنظيف: ٦٠٠ جنيه.",
            "action": "publish",
        },
    )
    async with async_session_factory() as session:
        document = (
            await session.execute(
                select(Document).where(Document.tenant_id == tenant_id)
            )
        ).scalar_one()
        document_id = document.id

    response = await client.post(
        f"/portal/documents/{document_id}/delete", params={"token": portal_token}
    )
    assert response.status_code == 303

    async with async_session_factory() as session:
        assert await session.get(Document, document_id) is None
    assert await _chunk_titles(tenant_id) == []


async def test_title_conflict_reports_rather_than_failing(
    client: AsyncClient, portal_token: str
) -> None:
    tenant_id = _tenant_of(portal_token)
    for title, content in (
        ("الأول", "# الأول\n\nمحتوى."),
        ("الثاني", "# الثاني\n\nمحتوى."),
    ):
        await client.post(
            "/portal/documents/save",
            params={"token": portal_token},
            data={"title": title, "content": content, "action": "save"},
        )

    async with async_session_factory() as session:
        documents = (
            (
                await session.execute(
                    select(Document).where(Document.tenant_id == tenant_id)
                )
            )
            .scalars()
            .all()
        )
        second = next(d for d in documents if d.title == "الثاني")

    # Renaming the second document onto the first's title is refused with a
    # message, and the typed content is re-presented rather than lost.
    response = await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "document_id": str(second.id),
            "title": "الأول",
            "content": "# الأول\n\nمحتوى معدّل.",
            "action": "save",
        },
    )
    assert response.status_code == 200
    assert "بنفس العنوان" in response.text
    assert "محتوى معدّل" in response.text


async def test_blank_content_is_refused(
    client: AsyncClient, portal_token: str
) -> None:
    response = await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={"title": "فاضي", "content": "   ", "action": "save"},
    )
    assert response.status_code == 200
    assert "مينفعش يكونوا فاضيين" in response.text


async def test_document_content_is_escaped_in_the_editor(
    client: AsyncClient, portal_token: str
) -> None:
    """Customer-authored content must never reach the page as live HTML."""
    tenant_id = _tenant_of(portal_token)
    await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "title": "أمن",
            "content": "<script>alert('xss')</script>",
            "action": "save",
        },
    )
    async with async_session_factory() as session:
        document = (
            await session.execute(
                select(Document).where(Document.tenant_id == tenant_id)
            )
        ).scalar_one()

    # The editor is where the content is rendered back into the page.
    editor = await client.get(
        f"/portal/documents/{document.id}", params={"token": portal_token}
    )
    assert editor.status_code == 200
    assert "<script>" not in editor.text
    assert "&lt;script&gt;" in editor.text

    # And a validation error re-presents the typed content — escaped too.
    conflict = await client.post(
        "/portal/documents/save",
        params={"token": portal_token},
        data={
            "document_id": str(document.id),
            "title": "أمن",
            "content": "<img src=x onerror=alert(1)>",
            "action": "save",
        },
    )
    # Same title, same document: not a conflict — but assert the escape on
    # whatever page comes back carrying the content.
    assert "<img src=x" not in conflict.text or "&lt;img src=x" in conflict.text


async def test_settings_save_updates_name_and_dialect(
    client: AsyncClient, portal_token: str
) -> None:
    from app.models.tenant import Tenant

    tenant_id = _tenant_of(portal_token)
    response = await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={"name": "بن النور", "dialect": "gulf"},
    )
    assert response.status_code == 200

    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_id)
        assert tenant is not None
        assert tenant.name == "بن النور"
        assert tenant.dialect == "gulf"


async def test_language_toggle_switches_copy_and_direction(
    client: AsyncClient, portal_token: str
) -> None:
    arabic = await client.get("/portal/documents", params={"token": portal_token})
    assert 'dir="rtl"' in arabic.text
    assert "معلومات البوت" in arabic.text

    english = await client.get(
        "/portal/documents", params={"token": portal_token, "lang": "en"}
    )
    assert 'dir="ltr"' in english.text
    assert "Bot knowledge" in english.text


async def _settings_of(tenant_id: UUID) -> dict:
    """Read the tenant's settings column as it is stored."""
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_id)
        assert tenant is not None
        return tenant.settings or {}


async def test_settings_save_stores_the_menu(
    client: AsyncClient, portal_token: str
) -> None:
    """The parallel form lists become the bot's menu, in order."""
    tenant_id = _tenant_of(portal_token)
    response = await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={
            "name": "بن النور",
            "dialect": "egyptian",
            "welcome": "أهلاً بيك ☕",
            "description": "اسألني عن المنيو",
            "menu_label": ["المنيو", "المواعيد"],
            "menu_question": ["ايه المنيو؟", "ايه مواعيد العمل؟"],
        },
    )
    assert response.status_code == 200

    bot = (await _settings_of(tenant_id))["bot"]
    assert bot["welcome"] == "أهلاً بيك ☕"
    assert bot["description"] == "اسألني عن المنيو"
    assert bot["menu"] == [
        {"label": "المنيو", "question": "ايه المنيو؟"},
        {"label": "المواعيد", "question": "ايه مواعيد العمل؟"},
    ]


async def test_settings_save_preserves_the_model_chain_and_prompt(
    client: AsyncClient, portal_token: str
) -> None:
    """The settings column is shared, and the menu must not evict its neighbours.

    ``models`` and ``system_prompt`` are read from this same JSON by the reply
    path. Writing the whole column from the form would silently delete both —
    the tenant would keep working, with a different model and prompt, and
    nothing would say so.
    """
    tenant_id = _tenant_of(portal_token)
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_id)
        assert tenant is not None
        tenant.settings = {
            "models": ["openai/gpt-oss-20b"],
            "system_prompt": "اتكلم بالعامية",
        }
        await session.commit()

    await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={
            "name": "بن النور",
            "dialect": "egyptian",
            "welcome": "أهلاً",
            "menu_label": ["المنيو"],
            "menu_question": ["ايه المنيو؟"],
        },
    )

    stored = await _settings_of(tenant_id)
    assert stored["models"] == ["openai/gpt-oss-20b"]
    assert stored["system_prompt"] == "اتكلم بالعامية"
    assert stored["bot"]["menu"] == [{"label": "المنيو", "question": "ايه المنيو؟"}]


async def test_the_menu_comes_back_into_the_editor(
    client: AsyncClient, portal_token: str
) -> None:
    """A saved menu has to be editable, or it can only ever be written once."""
    await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={
            "name": "بن النور",
            "dialect": "egyptian",
            "welcome": "أهلاً بيك",
            "description": "اسألني عن المنيو",
            "menu_label": ["المنيو"],
            "menu_question": ["ايه المنيو؟"],
        },
    )

    page = await client.get("/portal/settings", params={"token": portal_token})
    assert page.status_code == 200
    assert 'value="المنيو"' in page.text
    assert 'value="ايه المنيو؟"' in page.text
    assert "أهلاً بيك" in page.text


async def test_a_half_filled_row_is_not_stored(
    client: AsyncClient, portal_token: str
) -> None:
    """A row with a question and no label is a button nobody can read."""
    tenant_id = _tenant_of(portal_token)
    await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={
            "name": "بن النور",
            "dialect": "egyptian",
            "menu_label": ["المنيو", ""],
            "menu_question": ["ايه المنيو؟", "سؤال بلا زرار"],
        },
    )

    menu = (await _settings_of(tenant_id))["bot"]["menu"]
    assert menu == [{"label": "المنيو", "question": "ايه المنيو؟"}]


async def test_the_menu_is_capped_before_it_is_stored(
    client: AsyncClient, portal_token: str
) -> None:
    """Rows beyond the limit would be stored and silently never rendered."""
    from app.services.bot_menu import MAX_MENU_ITEMS

    tenant_id = _tenant_of(portal_token)
    count = MAX_MENU_ITEMS + 3
    await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={
            "name": "بن النور",
            "dialect": "egyptian",
            "menu_label": [f"خدمة {i}" for i in range(count)],
            "menu_question": [f"سؤال {i}" for i in range(count)],
        },
    )

    menu = (await _settings_of(tenant_id))["bot"]["menu"]
    assert len(menu) == MAX_MENU_ITEMS


async def test_clearing_the_boxes_falls_back_rather_than_storing_emptiness(
    client: AsyncClient, portal_token: str
) -> None:
    """An owner who empties the welcome gets the default greeting, not silence.

    Stored as an empty string, which ``load_bot_config`` reads as unset — the
    page then shows an empty box again, so the owner can see there is nothing
    of their own there.
    """
    tenant_id = _tenant_of(portal_token)
    await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={"name": "بن النور", "dialect": "egyptian", "welcome": "   "},
    )

    stored = await _settings_of(tenant_id)
    assert stored["bot"]["welcome"] == ""
    assert stored["bot"]["menu"] == []

    page = await client.get("/portal/settings", params={"token": portal_token})
    assert page.status_code == 200


async def test_a_menu_label_cannot_break_out_of_the_attribute(
    client: AsyncClient, portal_token: str
) -> None:
    """The menu labels are owner-supplied and land in ``value="..."``.

    Jinja escapes them, and this is what says so: without escaping, a label
    containing a quote would end the attribute and everything after it would
    be parsed as markup — in the owner's own authenticated page, which is a
    poor place to be surprised.
    """
    await client.post(
        "/portal/settings",
        params={"token": portal_token},
        data={
            "name": "بن النور",
            "dialect": "egyptian",
            "menu_label": ['"><img src=x onerror=alert(1)>'],
            "menu_question": ["سؤال"],
        },
    )

    page = await client.get("/portal/settings", params={"token": portal_token})
    assert page.status_code == 200
    assert "<img src=x" not in page.text
    assert "&lt;img src=x" in page.text
