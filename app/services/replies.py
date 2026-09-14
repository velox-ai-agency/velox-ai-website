"""Reply generation: prompt → model → persisted assistant message."""

import logging
from dataclasses import dataclass
from uuid import UUID

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.message import Message
from app.models.tenant import Tenant
from app.services.embeddings import EmbeddingError
from app.services.llm import CompletionResult, chat_completion
from app.services.prompts import load_history, resolve_system_prompt
from app.services.rag import RetrievedChunk, build_knowledge_block, search

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PreviewResult:
    """A test-your-bot answer, with where it came from.

    Attributes:
        text: The reply the bot would send.
        model: Which model in the chain answered.
        sources: Titles of the retrieved documents that shaped the answer.
            Shown in the portal so "the bot is wrong" can become "that
            document is out of date" — the same reason the demo harness
            prints retrieved titles.
    """

    text: str
    model: str
    sources: list[str]


async def _retrieve_knowledge(
    session: AsyncSession,
    tenant_id: UUID,
    query: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> tuple[str, list[str]]:
    """Retrieve knowledge for a query, degrading to none on failure.

    Shared by the real reply path and the portal's preview. Both failure
    modes degrade to the no-knowledge case rather than failing the request,
    and the savepoint is what makes the database case survivable — a failed
    SELECT would otherwise abort the transaction around the caller.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        query: The customer's latest turn.
        client: Injected HTTP client, forwarded to the embedding call.

    Returns:
        ``(knowledge_block, source_titles)`` — the prompt section, and the
        distinct titles of the chunks it was built from, in retrieval order.
    """
    if not settings.rag_enabled:
        return "", []
    try:
        async with session.begin_nested():
            chunks: list[RetrievedChunk] = await search(
                session, tenant_id, query, client=client
            )
        knowledge = build_knowledge_block(chunks)
        titles: list[str] = []
        for chunk in chunks:
            if chunk.title not in titles:
                titles.append(chunk.title)
        return knowledge, titles
    except (EmbeddingError, SQLAlchemyError) as exc:
        logger.warning(
            "reply.retrieval_failed tenant=%s error=%s", tenant_id, exc
        )
        return "", []


async def build_reply(
    session: AsyncSession,
    tenant_id: UUID,
    conversation_id: UUID,
    *,
    client: httpx.AsyncClient | None = None,
) -> CompletionResult:
    """Generate an assistant reply for a conversation's latest turn.

    The user's message is expected to be persisted already; it arrives at the
    model as the last item of the loaded history rather than being appended
    separately, so there is exactly one source of truth for what was said.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        conversation_id: Conversation to reply in.
        client: Injected HTTP client, forwarded to the LLM call.

    Returns:
        The completion, including which model answered.

    Raises:
        LookupError: If the tenant no longer exists.
        LLMError: If every model in the fallback chain failed.
    """
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise LookupError(f"tenant {tenant_id} not found")

    system_prompt = await resolve_system_prompt(session, tenant)
    history = await load_history(
        session, tenant_id, conversation_id, settings.conversation_history_limit
    )
    if not history:
        raise ValueError(f"conversation {conversation_id} has no messages to reply to")

    # Retrieval is keyed on the customer's latest turn, which is the one the
    # reply has to answer. An answer without business context is still a
    # useful answer, and this burst is already committed.
    last_user = next(
        (m["content"] for m in reversed(history) if m["role"] == "user"), ""
    )
    knowledge, _ = await _retrieve_knowledge(
        session, tenant_id, last_user, client=client
    )

    models = (tenant.settings or {}).get("models")
    if not isinstance(models, list) or not all(isinstance(m, str) for m in models):
        models = None

    result = await chat_completion(
        [{"role": "system", "content": system_prompt + knowledge}, *history],
        models=models,
        client=client,
    )
    logger.info(
        "reply.generated tenant=%s conversation=%s model=%s history=%d knowledge_chars=%d",
        tenant_id,
        conversation_id,
        result.model,
        len(history),
        len(knowledge),
    )
    return result


async def preview_reply(
    session: AsyncSession,
    tenant_id: UUID,
    question: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> PreviewResult:
    """Answer a test question without writing anything to the database.

    The portal's "test your bot" box must not pollute real conversations: the
    reply path persists a Message and expects the user's turn to already be
    one, so this builds the same prompt from the question alone and never
    constructs a Conversation or Message.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        question: What the owner typed, standing in for a customer's turn.
        client: Injected HTTP client, forwarded to the LLM call.

    Returns:
        The answer, the model that produced it, and which documents the
        answer was grounded in.

    Raises:
        LookupError: If the tenant no longer exists.
        LLMError: If every model in the fallback chain failed.
    """
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise LookupError(f"tenant {tenant_id} not found")

    system_prompt = await resolve_system_prompt(session, tenant)
    knowledge, sources = await _retrieve_knowledge(
        session, tenant_id, question, client=client
    )

    models = (tenant.settings or {}).get("models")
    if not isinstance(models, list) or not all(isinstance(m, str) for m in models):
        models = None

    result = await chat_completion(
        [
            {"role": "system", "content": system_prompt + knowledge},
            {"role": "user", "content": question},
        ],
        models=models,
        client=client,
    )
    logger.info(
        "reply.previewed tenant=%s model=%s knowledge_chars=%d sources=%d",
        tenant_id,
        result.model,
        len(knowledge),
        len(sources),
    )
    return PreviewResult(text=result.text, model=result.model, sources=sources)


async def persist_assistant_message(
    session: AsyncSession,
    tenant_id: UUID,
    conversation_id: UUID,
    result: CompletionResult,
) -> Message:
    """Store the assistant's reply and commit.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        conversation_id: Conversation the reply belongs to.
        result: The completion to store.

    Returns:
        The persisted message.
    """
    message = Message(
        tenant_id=tenant_id,
        conversation_id=conversation_id,
        role="assistant",
        content=result.text,
        tokens_used=result.completion_tokens,
    )
    session.add(message)
    await session.commit()
    return message
