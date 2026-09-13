"""LLM client with an ordered, multi-provider model fallback chain.

A tenant's reply should not fail because one upstream model — or one whole
upstream provider — is having a bad day, so each request walks the configured
chain and returns the first usable answer. Failures are collected rather than
swallowed: when every entry fails, the raised error carries each attempt so the
worker log explains exactly what happened.

Chain entries are provider-qualified. ``"nvidia:moonshotai/kimi-k3"`` targets
NVIDIA; a bare ``"google/gemini-2.5-flash"`` targets the default provider. The
qualifier is only recognised when the text before the first ``:`` names a
registered provider and contains no ``/`` — otherwise the whole string is a
model id for the default provider. That rule matters because OpenRouter's own
ids legitimately contain a colon (``google/gemini-2.0-flash-exp:free``), so
splitting on ``:`` unconditionally would silently mangle them.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when no entry in the fallback chain produced a usable reply."""

    def __init__(self, message: str, failures: list["ModelFailure"]) -> None:
        super().__init__(message)
        self.failures = failures


@dataclass(frozen=True)
class Provider:
    """One upstream OpenAI-compatible API."""

    name: str
    base_url: str
    api_key: str
    extra_headers: dict[str, str] = field(default_factory=dict)

    @property
    def configured(self) -> bool:
        """Whether this provider has enough configuration to be called."""
        return bool(self.api_key and self.base_url)


@dataclass(frozen=True)
class ChainEntry:
    """A model in the fallback chain, bound to the provider that serves it."""

    provider: Provider
    model: str

    @property
    def label(self) -> str:
        """Provider-qualified name, as it appears in logs and error messages."""
        return f"{self.provider.name}:{self.model}"


@dataclass
class ModelFailure:
    """One chain entry's failure within a fallback attempt."""

    provider: str
    model: str
    reason: str

    @property
    def label(self) -> str:
        """Provider-qualified name, as it appears in logs and error messages."""
        return f"{self.provider}:{self.model}"


@dataclass
class CompletionResult:
    """A successful completion."""

    text: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    failures: list[ModelFailure] = field(default_factory=list)


def provider_registry() -> dict[str, Provider]:
    """Build the provider registry from current settings.

    Rebuilt per call rather than cached at import time so that a test (or a
    process that reloads configuration) sees current values. Public because the
    embeddings client resolves its provider through the same registry, so a
    provider's base URL and key are configured in exactly one place.
    """
    return {
        "openrouter": Provider(
            name="openrouter",
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key,
            # OpenRouter attributes traffic by these; harmless to send, and the
            # dashboard is unusable without them.
            extra_headers={
                "HTTP-Referer": "https://velox.ai",
                "X-Title": "Velox-AI",
            },
        ),
        "nvidia": Provider(
            name="nvidia",
            base_url=settings.nvidia_base_url,
            api_key=settings.nvidia_api_key,
        ),
        # Registered mainly so the transcription client can resolve Groq's base
        # URL and key the same way embeddings resolves its provider, rather than
        # reading the settings directly. Groq serves an OpenAI-compatible API,
        # so a "groq:<model>" entry in the chat chain also works — incidental,
        # and no worse than any other unverified id.
        "groq": Provider(
            name="groq",
            base_url=settings.groq_base_url,
            api_key=settings.groq_api_key,
        ),
    }


def resolve_chain(models: list[str] | None = None) -> list[ChainEntry]:
    """Resolve configured model ids into provider-bound chain entries.

    Args:
        models: Override the configured chain, e.g. a tenant's own list.

    Returns:
        The ordered chain. Entries naming an unknown provider fall back to the
        default provider rather than being dropped, so a typo still surfaces as
        a visible failure instead of silently shortening the chain.
    """
    registry = provider_registry()
    default = registry.get(settings.llm_default_provider) or registry["openrouter"]
    entries: list[ChainEntry] = []
    for raw in models if models is not None else settings.llm_models:
        prefix, separator, remainder = raw.partition(":")
        if separator and remainder and "/" not in prefix and prefix in registry:
            entries.append(ChainEntry(provider=registry[prefix], model=remainder))
        else:
            entries.append(ChainEntry(provider=default, model=raw))
    return entries


def _finish_reason(payload: dict[str, Any]) -> str | None:
    """Return the first choice's finish reason, if the provider sent one."""
    choices = payload.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return None
    return choices[0].get("finish_reason")


def _empty_reason(payload: dict[str, Any]) -> str:
    """Explain an empty completion as precisely as the payload allows.

    A reasoning model emits its trace before its answer, and both draw on
    ``max_tokens``. Give one too small a budget and every token goes to the
    trace: the body comes back 200, ``content`` is null, and ``finish_reason``
    is ``length``. That is a configuration problem with a fix, not an upstream
    fault, and it must not read as "the model had nothing to say" — otherwise
    the fallback chain quietly routes every message to the next entry forever
    and nobody notices the primary is dead weight.
    """
    if _finish_reason(payload) == "length":
        return (
            "empty completion: the model hit max_tokens before emitting any content "
            "(reasoning models spend the budget on their trace first — raise "
            "LLM_MAX_TOKENS)"
        )
    return "empty completion"


def _extract_text(payload: dict[str, Any]) -> str:
    """Pull the assistant text out of an OpenAI-compatible response body.

    Args:
        payload: Parsed response JSON.

    Returns:
        The reply text, or an empty string if the payload had no usable content.
    """
    choices = payload.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    # Some providers return content as a list of parts.
    if isinstance(content, list):
        parts = [part.get("text", "") for part in content if isinstance(part, dict)]
        return "".join(parts).strip()
    return ""


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    models: list[str] | None = None,
    client: httpx.AsyncClient | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> CompletionResult:
    """Generate a completion, falling back through the configured chain.

    Args:
        messages: OpenAI-style chat messages, system prompt first.
        models: Override the configured fallback chain.
        client: Injected HTTP client (used by tests); one is created if omitted.
        temperature: Sampling temperature; defaults to the configured value.
        max_tokens: Reply length cap; defaults to the configured value.

    Returns:
        The first successful completion.

    Raises:
        LLMError: If every entry in the chain fails.
    """
    chain = resolve_chain(models)
    failures: list[ModelFailure] = []
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=settings.llm_timeout_seconds)

    try:
        for entry in chain:
            label = entry.label
            if not entry.provider.configured:
                # A missing key is a configuration mistake, not an upstream
                # outage; say so plainly instead of letting it 401 downstream.
                failures.append(
                    ModelFailure(
                        entry.provider.name,
                        entry.model,
                        f"provider {entry.provider.name!r} is not configured "
                        f"(set {entry.provider.name.upper()}_API_KEY)",
                    )
                )
                continue

            try:
                response = await http_client.post(
                    f"{entry.provider.base_url.rstrip('/')}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {entry.provider.api_key}",
                        "Content-Type": "application/json",
                        **entry.provider.extra_headers,
                    },
                    json={
                        "model": entry.model,
                        "messages": messages,
                        "temperature": (
                            settings.llm_temperature if temperature is None else temperature
                        ),
                        "max_tokens": settings.llm_max_tokens if max_tokens is None else max_tokens,
                    },
                )
            except httpx.HTTPError as exc:
                # httpcore builds every transport exception without a message, so
                # `str(exc)` is "" for a timeout, a reset connection and a refused
                # connect alike — a bare "transport error: " tells you nothing.
                # The type name is the only thing the exception reliably carries.
                detail = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
                failures.append(
                    ModelFailure(entry.provider.name, entry.model, f"transport error: {detail}")
                )
                logger.warning("llm.transport_error model=%s error=%s", label, detail)
                continue

            if response.status_code >= 400:
                failures.append(
                    ModelFailure(
                        entry.provider.name,
                        entry.model,
                        f"HTTP {response.status_code}: {response.text[:200]}",
                    )
                )
                logger.warning(
                    "llm.http_error model=%s status=%s", label, response.status_code
                )
                continue

            try:
                payload = response.json()
            except ValueError:
                failures.append(
                    ModelFailure(entry.provider.name, entry.model, "response was not JSON")
                )
                continue

            # A provider can return 200 with an error object instead of choices.
            if payload.get("error"):
                failures.append(
                    ModelFailure(
                        entry.provider.name,
                        entry.model,
                        f"provider error: {payload['error']}",
                    )
                )
                continue

            text = _extract_text(payload)
            if not text:
                failures.append(
                    ModelFailure(entry.provider.name, entry.model, _empty_reason(payload))
                )
                continue

            usage = payload.get("usage") or {}
            logger.info(
                "llm.success model=%s provider=%s chars=%d",
                entry.model,
                entry.provider.name,
                len(text),
            )
            return CompletionResult(
                text=text,
                model=payload.get("model", entry.model),
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                failures=failures,
            )
    finally:
        if owns_client:
            await http_client.aclose()

    raise LLMError(
        f"all {len(chain)} model(s) failed: "
        + "; ".join(f"{f.label} -> {f.reason}" for f in failures),
        failures,
    )
