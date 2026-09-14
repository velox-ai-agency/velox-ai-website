"""Document storage: the editable source of truth above the chunk index.

``knowledge_base`` stores overlapping chunks and is therefore write-only from
the owner's point of view — their own content could not be shown or edited.
Every write path (the portal, the CLI import) goes through here, keeping
``documents`` and the chunk index in step.
"""

import logging
from uuid import UUID

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.services.rag import ingest_document

logger = logging.getLogger(__name__)


class DocumentTitleConflict(Exception):
    """Another document of this tenant already holds the title."""


async def list_documents(session: AsyncSession, tenant_id: UUID) -> list[Document]:
    """List a tenant's documents, most recently updated first.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.

    Returns:
        The tenant's documents.
    """
    result = await session.execute(
        select(Document)
        .where(Document.tenant_id == tenant_id)
        .order_by(Document.updated_at.desc(), Document.title)
    )
    return list(result.scalars().all())


async def get_document(
    session: AsyncSession, tenant_id: UUID, document_id: UUID
) -> Document:
    """Fetch one document, scoped to the tenant in the WHERE clause.

    Filtering by ``(tenant_id, id)`` together — rather than fetching by id and
    checking ownership afterwards — is the structural tenant isolation: a
    foreign document id is simply not found, and the portal returns 404 rather
    than confirming it exists.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        document_id: Document to fetch.

    Returns:
        The document.

    Raises:
        LookupError: If no such document belongs to this tenant.
    """
    document = (
        await session.execute(
            select(Document).where(
                Document.tenant_id == tenant_id, Document.id == document_id
            )
        )
    ).scalar_one_or_none()
    if document is None:
        raise LookupError(f"document {document_id} not found for tenant {tenant_id}")
    return document


async def _drop_chunks(session: AsyncSession, tenant_id: UUID, title: str) -> None:
    """Delete this title's chunks without committing.

    The caller commits, so the document row and its index entries change
    together.
    """
    await session.execute(
        delete(KnowledgeBase).where(
            KnowledgeBase.tenant_id == tenant_id, KnowledgeBase.title == title
        )
    )


async def save_document(
    session: AsyncSession,
    tenant_id: UUID,
    title: str,
    content: str,
    *,
    status: str = "published",
    source: str = "portal",
    document_id: UUID | None = None,
    client: httpx.AsyncClient | None = None,
) -> Document:
    """Create or update a document and rebuild its chunks.

    The title is the chunk-replacement key, so a rename deletes the old
    title's chunks in the same flow — otherwise the old copy keeps competing
    with the new one for retrieval slots.

    A draft is NEVER in the index: saving as draft removes any chunks the
    title held, so demoting a published document pulls it out of what the bot
    can see.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        title: Document title; unique within the tenant.
        content: The document text.
        status: ``published`` or ``draft``.
        source: ``portal`` or ``ingest`` — who wrote it.
        document_id: Existing document to update; None creates one (or
            replaces an existing document of the same title).
        client: Injected HTTP client for the embedding and question
            generation calls (used by tests).

    Returns:
        The saved document.

    Raises:
        LookupError: If ``document_id`` names no document of this tenant.
        DocumentTitleConflict: If another document of this tenant holds the
            title.
        ValueError: If the title or content is blank.
        EmbeddingError: If publishing and the embedding provider failed. The
            document row is already saved at that point — deliberately, since
            the alternative (chunks with no document) would put content in the
            index that no one can edit. A published document whose chunks
            failed to embed is invisible to the bot, which degrades to a
            deflection rather than a wrong answer.
    """
    if not title.strip():
        raise ValueError("title must not be blank")
    if not content.strip():
        raise ValueError("content must not be blank")
    if status not in ("published", "draft"):
        raise ValueError(f"unknown status {status!r}")

    if document_id is not None:
        document = await get_document(session, tenant_id, document_id)
    else:
        document = (
            await session.execute(
                select(Document).where(
                    Document.tenant_id == tenant_id, Document.title == title
                )
            )
        ).scalar_one_or_none()

    # The unique constraint would catch a same-title collision anyway, but
    # checking here turns it into a named error the portal can show — for a
    # rename onto a title another document already holds, and for a create,
    # which reaches this point with document=None only after the by-title
    # lookup above missed, so this second check is what a race would hit.
    holder = (
        await session.execute(
            select(Document.id).where(
                Document.tenant_id == tenant_id, Document.title == title
            )
        )
    ).scalar_one_or_none()
    if document is None:
        if holder is not None:
            raise DocumentTitleConflict(title)
        document = Document(tenant_id=tenant_id, title=title)
    elif holder is not None and holder != document.id:
        raise DocumentTitleConflict(title)

    old_title = document.title
    document.title = title
    document.content = content
    document.status = status
    document.source = source
    session.add(document)

    # A renamed document's old chunks must go, and a draft must not be
    # retrievable at all. Both are index repairs, done before the row is
    # committed so nothing can observe a half-migrated state.
    if old_title != title:
        await _drop_chunks(session, tenant_id, old_title)
    if status == "draft":
        await _drop_chunks(session, tenant_id, title)
    await session.commit()

    if status == "published":
        # ingest_document deletes this title's chunks and re-inserts fresh
        # ones, committing internally. Reused rather than reimplemented:
        # chunking, question generation, embedding and replacement already
        # live there.
        await ingest_document(
            session, tenant_id, title, content, client=client
        )

    logger.info(
        "document.saved tenant=%s title=%s status=%s source=%s characters=%d renamed=%s",
        tenant_id,
        title,
        status,
        source,
        len(content),
        old_title != title,
    )
    return document


async def delete_document(
    session: AsyncSession, tenant_id: UUID, document_id: UUID
) -> None:
    """Delete a document and every chunk it produced.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        document_id: Document to delete.

    Raises:
        LookupError: If no such document belongs to this tenant.
    """
    document = await get_document(session, tenant_id, document_id)
    # The title is read while the instance is live, before the delete below
    # can expire it.
    title = document.title
    await session.delete(document)
    await _drop_chunks(session, tenant_id, title)
    await session.commit()
    logger.info(
        "document.deleted tenant=%s title=%s", tenant_id, title
    )
