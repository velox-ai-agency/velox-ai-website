"""Admin panel — the owner-facing view of what the bot knows and who it talked to.

Gated by the same ``current_tenant`` dependency as the portal, which means the
tenant is learned from the signed token and never from a request field. That
is the entire authorisation story, so it is worth being explicit about what it
does and does not cover: it proves the caller holds a link we issued for one
tenant, and it scopes every query below to that tenant. It is not a login, and
there is nothing here to steal with a stolen link that the portal would not
already have given away — the portal shows the same knowledge and the same
conversations. This route is a second door onto the same room, not a wider one.

The panel reads the **live** system, not the demo page's widget traffic: the
demo chat is deliberately write-free, so what appears here is real channel
traffic from WhatsApp and Telegram.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.tenant import Tenant
from app.portal.deps import TOKEN_COOKIE, current_tenant
from app.portal.templates import render, resolve_language
from app.services import conversations as conversation_service
from app.services import documents as document_service
from app.services.embeddings import EmbeddingError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


class ConversationOut(BaseModel):
    """One conversation, with the peer identity already masked."""

    id: str
    channel: str
    peer: str = Field(
        description="Masked channel identity. Masked by ``mask_peer`` before "
        "it reaches this schema, so an unmasked number has no path to the "
        "browser even if the template is later changed."
    )
    status: str
    updated_at: str


class DocumentOut(BaseModel):
    """One knowledge document."""

    id: str
    title: str
    status: str
    source: str
    updated_at: str


class DocumentIn(BaseModel):
    """A document the owner is adding from the panel."""

    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    publish: bool = Field(
        default=True,
        description="Publish indexes the document immediately, which is what "
        "makes the bot able to answer from it. False saves a draft, which is "
        "never indexed.",
    )


# --- Page -----------------------------------------------------------------


@router.get("")
async def admin_page(
    request: Request,
    tenant: Tenant = Depends(current_tenant),
) -> object:
    """Render the admin panel shell; the panels load their data over the API.

    The token rides the query string when the panel is opened directly from an
    issued link, and the panels' ``fetch`` calls carry no query string of their
    own. So the cookie is set here on that first entry, exactly as the portal's
    entry route does — without it, a panel opened from a link renders and then
    fails every call it makes.
    """
    response = render(
        request,
        "admin.html",
        resolve_language(request),
        tenant_name=tenant.name,
        active_nav="admin",
    )
    token = request.query_params.get("token")
    if token:
        response.set_cookie(
            TOKEN_COOKIE,
            token,
            samesite="lax",
            httponly=True,
            # Not `secure` for the same reason as the portal: the demos are
            # shown over an SSH port-forward, where a Secure cookie would
            # silently fail to persist.
        )
    return response


# --- API ------------------------------------------------------------------


@router.get("/api/conversations")
async def list_conversations(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Recent conversations for the calling tenant, most recently active first."""
    conversations, total = await conversation_service.list_conversations(
        session, tenant.id, limit=limit, offset=offset
    )
    return {
        "total": total,
        "conversations": [
            ConversationOut(
                id=str(conversation.id),
                channel=conversation.channel,
                peer=conversation_service.mask_peer(conversation.customer_phone),
                status=conversation.status,
                updated_at=conversation.updated_at.isoformat(),
            )
            for conversation in conversations
        ],
    }


@router.get("/api/documents")
async def list_documents(
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Every knowledge document this tenant holds, drafts included."""
    documents = await document_service.list_documents(session, tenant.id)
    return {
        "documents": [
            DocumentOut(
                id=str(document.id),
                title=document.title,
                status=document.status,
                source=document.source,
                updated_at=document.updated_at.isoformat(),
            )
            for document in documents
        ]
    }


@router.post("/api/documents", status_code=status.HTTP_201_CREATED)
async def create_document(
    payload: DocumentIn,
    tenant: Tenant = Depends(current_tenant),
    session: AsyncSession = Depends(get_db),
) -> DocumentOut:
    """Add a knowledge document, optionally publishing it to the index.

    Publishing is what puts the text in front of the model, so it costs an
    embedding call and a question-generation call per chunk — paid once here,
    off the request path a customer ever waits on.

    Raises:
        HTTPException: 409 when the tenant already holds the title, 422 for a
            blank title or body, 502 when the document saved but its chunks
            could not be indexed.
    """
    tenant_id = tenant.id
    try:
        document = await document_service.save_document(
            session,
            tenant_id,
            payload.title,
            payload.content,
            status="published" if payload.publish else "draft",
            source="admin",
        )
    except document_service.DocumentTitleConflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="a document with this title already exists",
        )
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="title and content must not be blank",
        )
    except EmbeddingError:
        # The row is saved and its chunks are not. That is the safe direction —
        # an unindexed document deflects instead of answering — but it is not
        # what the owner asked for, so it is reported rather than swallowed.
        logger.warning(
            "admin.embed_failed tenant=%s title=%s", tenant_id, payload.title
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="the document was saved but could not be indexed; retry to publish it",
        )

    logger.info(
        "admin.document_added tenant=%s title=%s status=%s",
        tenant_id,
        document.title,
        document.status,
    )
    return DocumentOut(
        id=str(document.id),
        title=document.title,
        status=document.status,
        source=document.source,
        updated_at=document.updated_at.isoformat(),
    )
