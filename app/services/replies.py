"""Reply generation: prompt → model → persisted assistant message."""

import logging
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
from app.services.rag import build_knowledge_block, search

logger = logging.getLogger(__name__)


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
    # reply has to answer. Both failure modes degrade to the no-knowledge case
    # rather than failing the request: an answer without business context is
    # still a useful answer, and this burst is already committed. The savepoint
    # is what makes the database case survivable — a failed SELECT would
    # otherwise abort the transaction and take the assistant-message insert
    # down with it, turning a degraded reply into no reply at all.
    knowledge = ""
    if settings.rag_enabled:
        last_user = next(
            (m["content"] for m in reversed(history) if m["role"] == "user"), ""
        )
        try:
            async with session.begin_nested():
                chunks = await search(session, tenant_id, last_user, client=client)
            knowledge = build_knowledge_block(chunks)
        except (EmbeddingError, SQLAlchemyError) as exc:
            logger.warning(
                "reply.retrieval_failed tenant=%s conversation=%s error=%s",
                tenant_id,
                conversation_id,
                exc,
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
