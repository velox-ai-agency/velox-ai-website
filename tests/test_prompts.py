"""Prompt engine tests — dialect register and template resolution order."""

from collections.abc import AsyncIterator, Callable
from uuid import UUID

import pytest
from sqlalchemy import delete

from app.core.database import async_session_factory
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.prompt_template import PromptTemplate
from app.models.tenant import Tenant
from app.services.prompts import (
    DIALECT_GUIDELINES,
    load_history,
    render_prompt,
    resolve_system_prompt,
)

AddTemplate = Callable[..., "UUID"]


@pytest.fixture
async def add_template(tenant_id: UUID) -> AsyncIterator[AddTemplate]:
    """Insert prompt templates and remove exactly those rows afterwards.

    Yields:
        A callable ``(dialect, prompt, *, shared=False)`` that returns the new
        row's id. Deleting by id keeps the shared (``tenant_id IS NULL``) rows
        this test created from leaking into other tests.
    """
    created: list[UUID] = []

    async def _add(dialect: str, prompt: str, *, shared: bool = False) -> UUID:
        async with async_session_factory() as session:
            template = PromptTemplate(
                tenant_id=None if shared else tenant_id,
                dialect=dialect,
                system_prompt=prompt,
            )
            session.add(template)
            await session.commit()
            created.append(template.id)
            return template.id

    yield _add

    async with async_session_factory() as session:
        if created:
            await session.execute(
                delete(PromptTemplate).where(PromptTemplate.id.in_(created))
            )
            await session.commit()


class TestRenderPrompt:
    """Token substitution, which has to tolerate tenant-authored text."""

    def test_business_name_is_substituted(self) -> None:
        """The tenant's name appears wherever the token is used."""
        rendered = render_prompt("مرحباً بك في {business_name}", business_name="مطعم النيل", dialect="egyptian")

        assert "مطعم النيل" in rendered
        assert "{business_name}" not in rendered

    def test_dialect_guidelines_are_injected(self) -> None:
        """Each dialect gets its own register guidance."""
        egyptian = render_prompt("{dialect_guidelines}", business_name="x", dialect="egyptian")
        gulf = render_prompt("{dialect_guidelines}", business_name="x", dialect="gulf")

        assert egyptian == DIALECT_GUIDELINES["egyptian"]
        assert gulf == DIALECT_GUIDELINES["gulf"]
        assert "حضرتك" in egyptian
        assert "أبشر" in gulf

    def test_unknown_dialect_falls_back_to_egyptian(self) -> None:
        """An unrecognised dialect still produces usable instructions."""
        rendered = render_prompt("{dialect_guidelines}", business_name="x", dialect="moroccan")

        assert rendered == DIALECT_GUIDELINES["egyptian"]

    def test_stray_braces_survive(self) -> None:
        """Marketing copy with braces must not raise or mangle the prompt."""
        rendered = render_prompt(
            "خصم {50%} على {business_name} و{غير_معروف}", business_name="النيل", dialect="egyptian"
        )

        assert rendered == "خصم {50%} على النيل و{غير_معروف}"


class TestResolveSystemPrompt:
    """Which persona a tenant's replies actually use."""

    async def test_builtin_prompt_used_when_no_templates_exist(self, tenant_id) -> None:
        """A fresh database still gets a dialect-aware persona."""
        async with async_session_factory() as session:
            tenant = await session.get(Tenant, tenant_id)
            prompt = await resolve_system_prompt(session, tenant)

        assert tenant.name in prompt
        assert DIALECT_GUIDELINES["egyptian"] in prompt

    async def test_shared_template_used_when_tenant_has_none(
        self, tenant_id, add_template
    ) -> None:
        """The dialect default applies to tenants without a custom persona."""
        await add_template("egyptian", "SHARED PERSONA", shared=True)

        async with async_session_factory() as session:
            tenant = await session.get(Tenant, tenant_id)
            prompt = await resolve_system_prompt(session, tenant)

        assert prompt == "SHARED PERSONA"

    async def test_tenant_template_beats_shared_template(
        self, tenant_id, add_template
    ) -> None:
        """A tenant's own persona wins over the dialect default."""
        await add_template("egyptian", "SHARED PERSONA", shared=True)
        await add_template("egyptian", "TENANT PERSONA")

        async with async_session_factory() as session:
            tenant = await session.get(Tenant, tenant_id)
            prompt = await resolve_system_prompt(session, tenant)

        assert prompt == "TENANT PERSONA"

    async def test_settings_override_beats_every_template(
        self, tenant_id, add_template
    ) -> None:
        """An ad-hoc override in tenant settings takes precedence."""
        await add_template("egyptian", "TENANT PERSONA")

        async with async_session_factory() as session:
            tenant = await session.get(Tenant, tenant_id)
            tenant.settings = {"system_prompt": "OVERRIDE for {business_name}"}
            await session.commit()
            try:
                prompt = await resolve_system_prompt(session, tenant)
            finally:
                tenant.settings = None
                await session.commit()

        assert prompt == f"OVERRIDE for {tenant.name}"


class TestLoadHistory:
    """Context assembly — the model must see the conversation in order."""

    @staticmethod
    async def _conversation(tenant_id: UUID, peer: str) -> UUID:
        async with async_session_factory() as session:
            conversation = Conversation(
                tenant_id=tenant_id, customer_phone=peer, channel="telegram"
            )
            session.add(conversation)
            await session.commit()
            return conversation.id

    @staticmethod
    async def _append(tenant_id: UUID, conversation_id: UUID, role: str, text: str) -> None:
        # One transaction per message, as the worker does it: created_at comes
        # from the database clock, so rows sharing a transaction would share a
        # timestamp and their order would fall to the id tie-break.
        async with async_session_factory() as session:
            session.add(
                Message(
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    role=role,
                    content=text,
                )
            )
            await session.commit()

    async def test_messages_come_back_oldest_first(self, tenant_id) -> None:
        """History reads chronologically, not newest-first."""
        conversation_id = await self._conversation(tenant_id, "555000111")
        for role, text in [("user", "one"), ("assistant", "two"), ("user", "three")]:
            await self._append(tenant_id, conversation_id, role, text)

        async with async_session_factory() as session:
            history = await load_history(session, tenant_id, conversation_id, limit=10)

        assert [m["content"] for m in history] == ["one", "two", "three"]
        assert history[0]["role"] == "user"

    async def test_limit_keeps_the_most_recent_messages(self, tenant_id) -> None:
        """A long conversation is trimmed from the top, keeping recent context."""
        conversation_id = await self._conversation(tenant_id, "555000222")
        for offset in range(5):
            await self._append(tenant_id, conversation_id, "user", f"msg-{offset}")

        async with async_session_factory() as session:
            history = await load_history(session, tenant_id, conversation_id, limit=2)

        assert [m["content"] for m in history] == ["msg-3", "msg-4"]
