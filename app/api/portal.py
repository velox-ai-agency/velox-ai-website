"""Customer portal routes.

One owner, one signed link, four screens: what the bot knows, a test box,
shop settings, and real conversations. Every route learns the caller from
``current_tenant`` — never from a form field — and every data call is
tenant-scoped in its WHERE clause.

Auth failures all render one page: a tampered link, an unknown tenant, a
deactivated tenant and a revoked link are indistinguishable to the caller, so
the portal never confirms whether a tenant exists.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.models.document import Document
from app.models.tenant import Tenant
from app.portal.deps import TOKEN_COOKIE, current_tenant
from app.portal.templates import render, resolve_language
from app.services import conversations as conversation_service
from app.services import documents as document_service
from app.services.bot_menu import (
    MAX_MENU_ITEMS,
    BotConfig,
    load_bot_config,
    parse_menu_rows,
)
from app.services.embeddings import EmbeddingError
from app.services.extraction import ExtractionError, extract
from app.services.llm import LLMError
from app.services.replies import preview_reply
from app.services.tenants import merge_tenant_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/portal", tags=["portal"])


def _portal_redirect(path: str, token: str | None = None) -> RedirectResponse:
    """Redirect within the portal, carrying the token only on first entry."""
    response = RedirectResponse(path, status_code=303)
    if token is not None:
        # The cookie is what keeps the owner signed in across portal
        # navigation. SameSite=Lax is the CSRF story for every POST here: a
        # cross-site form submission cannot carry it, and there is no other
        # ambient authority. HttpOnly keeps the token out of page JavaScript.
        response.set_cookie(
            TOKEN_COOKIE,
            token,
            samesite="lax",
            httponly=True,
            # Not `secure` because the portal is also reached over the SSH
            # port-forward during demos, where a Secure cookie would silently
            # fail to persist. Behind the HTTPS tunnel the cookie is still
            # only sent to that origin.
        )
    return response


async def _rate_limit_test(tenant_id: UUID) -> bool:
    """Count a test-your-bot call against the tenant's hourly budget.

    Each call costs a real model invocation, so a stuck retry loop must not
    be able to burn the provider budget. The counter is a Redis INCR with a
    one-hour TTL — set on the first hit only, so the window is "this hour
    since the first call", which is the honest shape for a page used in
    bursts.

    Args:
        tenant_id: The tenant asking.

    Returns:
        True if the call may proceed, False if the budget is spent.
    """
    redis = await get_redis()
    key = f"portal:test:{tenant_id}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 3600)
    return count <= settings.portal_test_rate_limit_per_hour


def _unique_title(base: str, taken: set[str]) -> str:
    """Suffix a draft title until it does not collide with an existing one.

    Args:
        base: The preferred title, usually the uploaded file's name.
        taken: Titles this tenant already holds.

    Returns:
        A title not in ``taken``.
    """
    title = base.strip() or "قائمة الأسعار"
    candidate = title
    index = 2
    while candidate in taken:
        candidate = f"{title} ({index})"
        index += 1
    return candidate


# --- Entry ---------------------------------------------------------------


@router.get("")
async def portal_entry(
    request: Request,
    tenant: Tenant = Depends(current_tenant),
) -> RedirectResponse:
    """First entry: validate the link's token, remember it, land on documents.

    Raises:
        TokenError: Via the dependency, when the token is missing or invalid —
            rendered as the invalid-link page by the app's exception handler.
    """
    token = request.query_params.get("token")
    return _portal_redirect("/portal/documents", token=token)


# --- Documents ------------------------------------------------------------


@router.get("/documents")
async def documents_page(
    request: Request,
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """List what the bot knows."""
    tenant_id = tenant.id
    lang = resolve_language(request)
    documents = await document_service.list_documents(session, tenant_id)
    return render(
        request,
        "documents.html",
        lang,
        tenant_name=tenant.name,
        active_nav="documents",
        documents=documents,
    )


async def _render_editor(
    request: Request,
    tenant: Tenant,
    document: Document | None,
    lang: str,
    *,
    error: str | None = None,
    draft_title: str = "",
    draft_content: str = "",
):
    """Render the document editor, for both new and existing documents.

    ``draft_*`` re-present what the owner typed after a validation error —
    losing an edit to an error message is worse than the error itself.
    """
    return render(
        request,
        "editor.html",
        lang,
        tenant_name=tenant.name,
        active_nav="documents",
        document=document,
        error=error,
        draft_title=draft_title or (document.title if document else ""),
        draft_content=draft_content or (document.content if document else ""),
    )


@router.get("/documents/new")
async def new_document_page(
    request: Request,
    tenant: Tenant = Depends(current_tenant),
):
    """Editor for a document that does not exist yet."""
    return await _render_editor(
        request, tenant, None, resolve_language(request)
    )


@router.get("/documents/{document_id}")
async def edit_document_page(
    request: Request,
    document_id: UUID,
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """Editor for an existing document.

    A document id from another tenant is not found — the lookup filters on
    both — and renders the portal's 404, which does not confirm it exists.
    """
    lang = resolve_language(request)
    try:
        document = await document_service.get_document(
            session, tenant.id, document_id
        )
    except LookupError:
        return render(
            request,
            "notfound.html",
            lang,
            tenant_name=tenant.name,
            status_code=404,
        )
    return await _render_editor(request, tenant, document, lang)


@router.post("/documents/save")
async def save_document(
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    action: str = Form("save"),
    document_id: UUID | None = Form(None),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """Create or update a document; ``publish`` also indexes it.

    Post-redirect-get throughout, so a refresh after saving never re-submits.
    """
    tenant_id = tenant.id
    lang = resolve_language(request)
    status = "published" if action == "publish" else "draft"

    try:
        document = await document_service.save_document(
            session,
            tenant_id,
            title,
            content,
            status=status,
            source="portal",
            document_id=document_id,
        )
    except document_service.DocumentTitleConflict:
        return await _render_editor(
            request,
            tenant,
            None,
            lang,
            error=lang_error(lang, "title_taken"),
            draft_title=title,
            draft_content=content,
        )
    except ValueError:
        return await _render_editor(
            request,
            tenant,
            None,
            lang,
            error=lang_error(lang, "blank"),
            draft_title=title,
            draft_content=content,
        )
    except EmbeddingError:
        # The document row was saved but its chunks were not — the safe
        # failure, since an unindexed document degrades to a deflection
        # rather than a wrong answer. Tell the owner to retry the publish.
        logger.warning(
            "portal.publish_embed_failed tenant=%s title=%s", tenant_id, title
        )
        return await _render_editor(
            request,
            tenant,
            None,
            lang,
            error=lang_error(lang, "embed_failed"),
            draft_title=title,
            draft_content=content,
        )
    except LookupError:
        return render(
            request, "notfound.html", lang, tenant_name=tenant.name, status_code=404
        )

    return _portal_redirect(f"/portal/documents/{document.id}")


@router.post("/documents/{document_id}/delete")
async def delete_document(
    request: Request,
    document_id: UUID,
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """Delete a document and every chunk it produced."""
    lang = resolve_language(request)
    try:
        await document_service.delete_document(session, tenant.id, document_id)
    except LookupError:
        return render(
            request, "notfound.html", lang, tenant_name=tenant.name, status_code=404
        )
    return _portal_redirect("/portal/documents")


# --- Upload ---------------------------------------------------------------


@router.post("/upload")
async def upload_price_list(
    request: Request,
    file: UploadFile = File(...),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """Extract an uploaded file into a DRAFT the owner must review.

    This is the whole safety design of auto-import in one place: the
    extraction lands as a draft, drafts are not retrievable, and only
    pressing publish chunks and embeds. A misread number cannot become a
    price told to a real customer without a person having seen it.
    """
    tenant_id = tenant.id
    lang = resolve_language(request)

    data = await file.read(settings.portal_max_upload_bytes + 1)
    if len(data) > settings.portal_max_upload_bytes:
        return await _documents_with_error(
            request, tenant, session, lang, "upload.too_large"
        )

    try:
        text = extract(data, file.filename or "")
    except ExtractionError:
        return await _documents_with_error(
            request, tenant, session, lang, "upload.failed"
        )

    filename = (file.filename or "قائمة الأسعار").rsplit(".", 1)[0]
    taken = {
        document.title
        for document in await document_service.list_documents(session, tenant_id)
    }
    title = _unique_title(filename, taken)
    document = await document_service.save_document(
        session,
        tenant_id,
        title,
        text,
        status="draft",
        source="portal",
    )
    # Land directly in the editor: the review is the next thing the owner
    # must do, and the draft banner says what state the document is in.
    return _portal_redirect(f"/portal/documents/{document.id}")


async def _documents_with_error(
    request: Request,
    tenant: Tenant,
    session: AsyncSession,
    lang: str,
    error_key: str,
):
    """Re-render the documents page with an upload error."""
    documents = await document_service.list_documents(session, tenant.id)
    return render(
        request,
        "documents.html",
        lang,
        tenant_name=tenant.name,
        active_nav="documents",
        documents=documents,
        upload_error_key=error_key,
    )


def lang_error(lang: str, key: str) -> str:
    """Editor error copy, kept out of the string table for locality.

    Args:
        lang: The resolved language.
        key: Which validation failed.

    Returns:
        The message in the owner's language.
    """
    if lang == "en":
        return {
            "title_taken": "Another document already has that title.",
            "blank": "Title and text must not be empty.",
            "embed_failed": (
                "Saved, but indexing failed — the bot has not seen this "
                "version yet. Press publish again in a moment."
            ),
        }.get(key, "Something went wrong. Please try again.")
    return {
        "title_taken": "فيه مستند تاني بنفس العنوان ده.",
        "blank": "العنوان والنص مينفعش يكونوا فاضيين.",
        "embed_failed": (
            "اتحفظ، بس فشل دخوله للفهرس — البوت لسه مش شايف النسخة دي. "
            "اضغط نشر تاني بعد شوية."
        ),
    }.get(key, "حصل خطأ. جرّب تاني.")


# --- Test your bot ---------------------------------------------------------


@router.get("/test")
async def test_page(
    request: Request,
    tenant: Tenant = Depends(current_tenant),
):
    """The test box. Costs nothing until a question is asked."""
    return render(
        request,
        "test.html",
        resolve_language(request),
        tenant_name=tenant.name,
        active_nav="test",
        answer=None,
        question="",
        sources=[],
        error=None,
    )


@router.post("/test")
async def ask_test_question(
    request: Request,
    question: str = Form(...),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """Answer a test question without writing anything to the database."""
    tenant_id = tenant.id
    lang = resolve_language(request)

    if not question.strip():
        return render(
            request,
            "test.html",
            lang,
            tenant_name=tenant.name,
            active_nav="test",
            answer=None,
            question=question,
            sources=[],
            error=None,
        )

    if not await _rate_limit_test(tenant_id):
        return render(
            request,
            "test.html",
            lang,
            tenant_name=tenant.name,
            active_nav="test",
            answer=None,
            question=question,
            sources=[],
            error="test.rate_limited",
        )

    try:
        result = await preview_reply(session, tenant_id, question)
    except LLMError:
        logger.warning("portal.test_failed tenant=%s", tenant_id)
        return render(
            request,
            "test.html",
            lang,
            tenant_name=tenant.name,
            active_nav="test",
            answer=None,
            question=question,
            sources=[],
            error="test.failed",
        )

    return render(
        request,
        "test.html",
        lang,
        tenant_name=tenant.name,
        active_nav="test",
        answer=result.text,
        question=question,
        sources=result.sources,
        error=None,
    )


# --- Shop settings ---------------------------------------------------------


@router.get("/settings")
async def settings_page(
    request: Request,
    tenant: Tenant = Depends(current_tenant),
):
    """Everything the owner can change about how their bot behaves."""
    config = load_bot_config(tenant)
    return render(
        request,
        "settings.html",
        resolve_language(request),
        tenant_name=tenant.name,
        active_nav="settings",
        saved=False,
        **settings_context(
            tenant,
            config,
            # An unset welcome is rendered as an empty box, not as the default
            # text: showing the fallback as if the owner had written it would
            # make "clear the box to get the default" impossible to express.
            welcome=_configured(tenant, "welcome"),
            description=_configured(tenant, "description"),
        ),
    )


def _configured(tenant: Tenant, key: str) -> str:
    """Read a raw ``bot`` string as the owner typed it, possibly empty.

    Separate from :func:`load_bot_config`, which substitutes defaults. The
    editor needs the value that was actually stored — otherwise saving the
    form once would silently bake today's default into the tenant's settings.
    """
    settings_json = tenant.settings if isinstance(tenant.settings, dict) else {}
    bot = settings_json.get("bot")
    if not isinstance(bot, dict):
        return ""
    value = bot.get(key)
    return value if isinstance(value, str) else ""


def settings_context(
    tenant: Tenant, config: BotConfig, *, welcome: str, description: str
) -> dict:
    """Build the template context the settings screen renders from."""
    return {
        "current_name": tenant.name,
        "current_dialect": (
            tenant.dialect if tenant.dialect in ("egyptian", "gulf") else "egyptian"
        ),
        "current_welcome": welcome,
        "current_description": description,
        "current_menu": [
            {"label": item.label, "question": item.question} for item in config.menu
        ],
        "menu_limit": MAX_MENU_ITEMS,
    }


@router.post("/settings")
async def save_settings(
    request: Request,
    name: str = Form(...),
    dialect: str = Form(...),
    welcome: str = Form(default=""),
    description: str = Form(default=""),
    menu_label: list[str] = Form(default=[]),
    menu_question: list[str] = Form(default=[]),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """Update the shop name, dialect, and how the bot presents itself."""
    lang = resolve_language(request)
    if dialect not in ("egyptian", "gulf"):
        dialect = "egyptian"
    tenant.name = name.strip() or tenant.name
    tenant.dialect = dialect

    # Written through the merge helper rather than assigned here: the settings
    # column also holds this tenant's model chain and custom prompt, and a
    # direct assignment would delete them.
    bot = {
        "welcome": welcome.strip(),
        "description": description.strip(),
        "menu": parse_menu_rows(menu_label, menu_question),
    }
    await merge_tenant_settings(session, tenant, {"bot": bot})

    logger.info(
        "portal.settings_saved tenant=%s dialect=%s menu_items=%d",
        tenant.id,
        dialect,
        len(bot["menu"]),
    )
    config = load_bot_config(tenant)
    return render(
        request,
        "settings.html",
        lang,
        tenant_name=tenant.name,
        active_nav="settings",
        saved=True,
        **settings_context(
            tenant, config, welcome=bot["welcome"], description=bot["description"]
        ),
    )


# --- Conversations ----------------------------------------------------------


@router.get("/conversations")
async def conversations_page(
    request: Request,
    page: int = 1,
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """List real conversations, newest activity first, numbers masked."""
    lang = resolve_language(request)
    page = max(1, page)
    per_page = 20
    conversations, total = await conversation_service.list_conversations(
        session, tenant.id, limit=per_page, offset=(page - 1) * per_page
    )
    masked = [
        {
            "conversation": conversation,
            "masked_peer": conversation_service.mask_peer(
                conversation.customer_phone
            ),
        }
        for conversation in conversations
    ]
    return render(
        request,
        "conversations.html",
        lang,
        tenant_name=tenant.name,
        active_nav="conversations",
        rows=masked,
        page=page,
        total_pages=max(1, -(-total // per_page)),
    )


@router.get("/conversations/{conversation_id}")
async def conversation_page(
    request: Request,
    conversation_id: UUID,
    page: int = 1,
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
):
    """Read one conversation's messages, oldest first."""
    lang = resolve_language(request)
    try:
        conversation = await conversation_service.get_conversation(
            session, tenant.id, conversation_id
        )
    except LookupError:
        return render(
            request,
            "notfound.html",
            lang,
            tenant_name=tenant.name,
            status_code=404,
        )

    page = max(1, page)
    per_page = 50
    messages = await conversation_service.list_messages(
        session,
        tenant.id,
        conversation.id,
        limit=per_page,
        offset=(page - 1) * per_page,
    )
    return render(
        request,
        "conversation.html",
        lang,
        tenant_name=tenant.name,
        active_nav="conversations",
        conversation=conversation,
        masked_peer=conversation_service.mask_peer(conversation.customer_phone),
        messages=messages,
        page=page,
        older_page=page + 1 if len(messages) == per_page else None,
    )
