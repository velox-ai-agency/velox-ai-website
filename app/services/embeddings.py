"""Embedding client.

Retrieval quality is entirely a function of embedding quality, so this leans on
the same provider registry the chat chain uses: a provider's base URL and key
are configured once, in one place, and both callers resolve them identically.

The one detail that is easy to get wrong is ``input_type``. The NVIDIA retrieval
models embed a *query* and a *passage* into deliberately different regions of
the same space, so a passage embedded as a query — or the reverse — degrades
matching silently rather than failing. Every call therefore has to say which
side it is on.
"""

import logging
from typing import Any, Literal

import httpx

from app.core.config import settings
from app.services.llm import Provider, provider_registry

logger = logging.getLogger(__name__)

InputType = Literal["query", "passage"]


class EmbeddingError(RuntimeError):
    """Raised when the embedding provider could not be used."""


def embedding_provider() -> Provider:
    """Resolve the provider that serves embeddings.

    Returns:
        The configured provider.

    Raises:
        EmbeddingError: If the name matches no registered provider, or that
            provider has no API key — both are configuration mistakes worth
            naming precisely rather than surfacing as a downstream 401.
    """
    registry = provider_registry()
    name = settings.embedding_provider
    provider = registry.get(name)
    if provider is None:
        known = ", ".join(sorted(registry))
        raise EmbeddingError(f"unknown embedding provider {name!r}; known: {known}")
    if not provider.configured:
        raise EmbeddingError(
            f"embedding provider {name!r} is not configured "
            f"(set {name.upper()}_API_KEY)"
        )
    return provider


def _extract_vectors(payload: dict[str, Any]) -> list[list[float]]:
    """Pull the vectors out of an OpenAI-compatible embeddings response.

    Args:
        payload: Parsed response JSON.

    Returns:
        One vector per input, in the order the inputs were sent.

    Raises:
        EmbeddingError: If the body carried no usable vectors.
    """
    data = payload.get("data")
    if not isinstance(data, list) or not data:
        raise EmbeddingError(f"no embeddings in response: {str(payload)[:200]}")
    # ``index`` is the provider's statement of which input this vector belongs
    # to; trusting list position instead would silently mis-pair vectors with
    # chunks under any batched or reordered response.
    ordered = sorted(data, key=lambda item: item.get("index", 0))
    vectors = [item.get("embedding") for item in ordered]
    if not all(isinstance(v, list) and v for v in vectors):
        raise EmbeddingError("response contained an empty embedding")
    return vectors


async def embed_texts(
    texts: list[str],
    *,
    input_type: InputType = "passage",
    client: httpx.AsyncClient | None = None,
    batch_size: int | None = None,
) -> list[list[float]]:
    """Embed texts, batching requests.

    Args:
        texts: Texts to embed. Empty strings are rejected by most providers, so
            callers should filter them; a blank entry here raises.
        input_type: Whether these are queries or the passages they match against.
        client: Injected HTTP client (used by tests); one is created if omitted.
        batch_size: Texts per request; defaults to the configured value.

    Returns:
        One vector per input, in input order.

    Raises:
        EmbeddingError: If the provider is unusable or returns a malformed body.
    """
    if not texts:
        return []
    if any(not text.strip() for text in texts):
        raise EmbeddingError("cannot embed blank text")

    provider = embedding_provider()
    size = batch_size or settings.embedding_batch_size
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=settings.llm_timeout_seconds)
    vectors: list[list[float]] = []

    try:
        for start in range(0, len(texts), size):
            batch = texts[start : start + size]
            try:
                response = await http_client.post(
                    f"{provider.base_url.rstrip('/')}/embeddings",
                    headers={
                        "Authorization": f"Bearer {provider.api_key}",
                        "Content-Type": "application/json",
                        **provider.extra_headers,
                    },
                    json={
                        "model": settings.embedding_model,
                        "input": batch,
                        "input_type": input_type,
                    },
                )
            except httpx.HTTPError as exc:
                raise EmbeddingError(f"transport error calling {provider.name}: {exc}") from exc

            if response.status_code >= 400:
                raise EmbeddingError(
                    f"{provider.name} returned HTTP {response.status_code} for "
                    f"{settings.embedding_model}: {response.text[:200]}"
                )
            try:
                payload = response.json()
            except ValueError as exc:
                raise EmbeddingError("embedding response was not JSON") from exc
            if payload.get("error"):
                raise EmbeddingError(f"provider error: {payload['error']}")

            vectors.extend(_extract_vectors(payload))
    finally:
        if owns_client:
            await http_client.aclose()

    if len(vectors) != len(texts):
        raise EmbeddingError(
            f"asked for {len(texts)} embeddings but got {len(vectors)}"
        )
    logger.info(
        "embeddings.ok provider=%s model=%s count=%d input_type=%s",
        provider.name,
        settings.embedding_model,
        len(vectors),
        input_type,
    )
    return vectors


async def embed_query(text: str, *, client: httpx.AsyncClient | None = None) -> list[float]:
    """Embed a single search query.

    Args:
        text: The query text.
        client: Injected HTTP client (used by tests).

    Returns:
        The query vector.
    """
    return (await embed_texts([text], input_type="query", client=client))[0]


async def embed_passages(
    texts: list[str], *, client: httpx.AsyncClient | None = None
) -> list[list[float]]:
    """Embed texts for storage.

    Args:
        texts: The passages to embed.
        client: Injected HTTP client (used by tests).

    Returns:
        One vector per passage.
    """
    return await embed_texts(texts, input_type="passage", client=client)
