"""Fallback-chain tests.

The chain exists so one flaky upstream model — or one flaky upstream provider —
cannot take a tenant's bot offline. These cover every way an entry can fail and
confirm the next one is tried, using a mock transport so no request leaves the
process.
"""

import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest

from app.core.config import settings
from app.services.llm import LLMError, chat_completion, resolve_chain

MESSAGES = [{"role": "user", "content": "مرحبا"}]
CHAIN = ["primary/model", "secondary/model"]

MockClientFactory = Callable[
    [dict[str, Any]], tuple[httpx.AsyncClient, list[httpx.Request]]
]


def _ok(text: str = "تمام يا فندم", model: str = "primary/model") -> tuple[int, dict[str, Any]]:
    """A well-formed OpenAI-compatible success body."""
    return 200, {
        "model": model,
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 5},
    }


@pytest.fixture
async def mock_client() -> AsyncIterator[MockClientFactory]:
    """A factory for clients whose responses are keyed by the requested model.

    Yields:
        A callable taking ``{model: (status, body) | exception}`` and returning
        ``(client, received_requests)``.
    """

    created: list[httpx.AsyncClient] = []

    def _make(outcomes: dict[str, Any]) -> tuple[httpx.AsyncClient, list[httpx.Request]]:
        calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            outcome = outcomes[json.loads(request.content)["model"]]
            if isinstance(outcome, httpx.Response):
                return outcome
            if isinstance(outcome, Exception):
                raise outcome
            status, body = outcome
            return httpx.Response(status, json=body)

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        created.append(client)
        return client, calls

    yield _make
    for client in created:
        await client.aclose()


@pytest.fixture
def providers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give both providers credentials so routing tests do not need a real key."""
    monkeypatch.setattr(settings, "openrouter_api_key", "test-openrouter-key")
    monkeypatch.setattr(settings, "nvidia_api_key", "test-nvidia-key")
    monkeypatch.setattr(settings, "llm_default_provider", "openrouter")


class TestResolveChain:
    """Turning configured ids into provider-bound entries."""

    def test_qualified_entry_binds_to_its_provider(self, providers) -> None:
        """An explicit ``provider:model`` picks that provider."""
        entry = resolve_chain(["nvidia:moonshotai/kimi-k3"])[0]

        assert entry.provider.name == "nvidia"
        assert entry.model == "moonshotai/kimi-k3"
        assert entry.label == "nvidia:moonshotai/kimi-k3"

    def test_unqualified_entry_uses_the_default_provider(self, providers) -> None:
        """A bare model id belongs to the default provider."""
        entry = resolve_chain(["google/gemini-2.5-flash"])[0]

        assert entry.provider.name == "openrouter"
        assert entry.model == "google/gemini-2.5-flash"

    def test_colon_in_a_model_id_is_not_a_provider_qualifier(self, providers) -> None:
        """OpenRouter suffixes like ``:free`` must survive intact.

        Splitting on ``:`` unconditionally would turn
        ``google/gemini-2.0-flash-exp:free`` into a lookup for a provider named
        ``google/gemini-2.0-flash-exp`` and silently rewrite the model id.
        """
        entry = resolve_chain(["google/gemini-2.0-flash-exp:free"])[0]

        assert entry.provider.name == "openrouter"
        assert entry.model == "google/gemini-2.0-flash-exp:free"

    def test_unknown_provider_prefix_is_kept_as_a_model_id(self, providers) -> None:
        """A prefix that names no provider is part of the model id."""
        entry = resolve_chain(["acme:some/model"])[0]

        assert entry.provider.name == "openrouter"
        assert entry.model == "acme:some/model"

    def test_nvidia_model_namespace_is_not_mistaken_for_a_provider(self, providers) -> None:
        """``nvidia/...`` on OpenRouter is a model namespace, not the provider.

        The qualifier rule requires the prefix to contain no ``/``, which is
        what keeps this id on the default provider.
        """
        entry = resolve_chain(["nvidia/llama-3.3-nemotron-super-49b-v1"])[0]

        assert entry.provider.name == "openrouter"
        assert entry.model == "nvidia/llama-3.3-nemotron-super-49b-v1"


class TestProviderRouting:
    """Which upstream a chain entry actually reaches."""

    async def test_qualified_entry_reaches_its_own_provider(
        self, mock_client, providers
    ) -> None:
        """The NVIDIA entry is sent to NVIDIA, with NVIDIA's key."""
        model = "nvidia:moonshotai/kimi-k3"
        client, calls = mock_client({"moonshotai/kimi-k3": _ok("أهلاً")})

        await chat_completion(MESSAGES, models=[model], client=client)

        assert calls[0].url.host == "integrate.api.nvidia.com"
        assert calls[0].headers["authorization"] == "Bearer test-nvidia-key"

    async def test_openrouter_entry_keeps_its_attribution_headers(
        self, mock_client, providers
    ) -> None:
        """OpenRouter-only headers are not leaked onto other providers."""
        client, calls = mock_client({"google/gemini-2.5-flash": _ok()})

        await chat_completion(MESSAGES, models=["google/gemini-2.5-flash"], client=client)

        assert calls[0].url.host == "openrouter.ai"
        assert calls[0].headers["x-title"] == "Velox-AI"

    async def test_chain_falls_through_across_providers(self, mock_client, providers) -> None:
        """A provider-wide outage falls through to the next provider."""
        chain = ["nvidia:moonshotai/kimi-k3", "google/gemini-2.5-flash"]
        client, calls = mock_client(
            {
                "moonshotai/kimi-k3": (503, {"error": "upstream unavailable"}),
                "google/gemini-2.5-flash": _ok("من المزوّد الثاني"),
            }
        )

        result = await chat_completion(MESSAGES, models=chain, client=client)

        assert result.text == "من المزوّد الثاني"
        assert [c.url.host for c in calls] == ["integrate.api.nvidia.com", "openrouter.ai"]
        failed = result.failures[0]
        assert (failed.provider, failed.model) == ("nvidia", "moonshotai/kimi-k3")
        assert failed.label == "nvidia:moonshotai/kimi-k3"

    async def test_unconfigured_provider_is_named_in_the_failure(
        self, mock_client, providers, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A missing key reads as a config mistake, not a mystery 401."""
        monkeypatch.setattr(settings, "nvidia_api_key", "")
        client, calls = mock_client({"google/gemini-2.5-flash": _ok()})

        result = await chat_completion(
            MESSAGES, models=["nvidia:moonshotai/kimi-k3", "google/gemini-2.5-flash"],
            client=client,
        )

        assert result.text == "تمام يا فندم"
        assert len(calls) == 1, "an unconfigured provider must not be called at all"
        assert "NVIDIA_API_KEY" in result.failures[0].reason


class TestFallbackChain:
    """Walking the model list until one answers."""

    async def test_primary_model_is_used_when_it_works(self, mock_client, providers) -> None:
        """The first model in the chain is tried first and its reply returned."""
        client, calls = mock_client({CHAIN[0]: _ok("أهلاً")})

        result = await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert result.text == "أهلاً"
        assert result.model == "primary/model"
        assert result.completion_tokens == 5
        assert len(calls) == 1, "a healthy primary should not burn fallbacks"
        assert not result.failures

    async def test_server_error_falls_through_to_next_model(self, mock_client, providers) -> None:
        """A 5xx from the primary is not fatal; the secondary answers."""
        client, calls = mock_client(
            {
                CHAIN[0]: (503, {"error": "upstream unavailable"}),
                CHAIN[1]: _ok("من النموذج الثاني"),
            }
        )

        result = await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert result.text == "من النموذج الثاني"
        assert [json.loads(c.content)["model"] for c in calls] == CHAIN
        assert len(result.failures) == 1
        assert result.failures[0].model == CHAIN[0]

    async def test_error_object_with_200_falls_through(self, mock_client, providers) -> None:
        """A provider can return 200 with an error body; that is still a failure."""
        client, _ = mock_client(
            {
                CHAIN[0]: (200, {"error": {"message": "rate limited", "code": 429}}),
                CHAIN[1]: _ok(),
            }
        )

        result = await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert result.text == "تمام يا فندم"
        assert "rate limited" in result.failures[0].reason

    async def test_empty_completion_falls_through(self, mock_client, providers) -> None:
        """A 200 with no usable content is a failure, not an empty reply."""
        client, _ = mock_client(
            {
                CHAIN[0]: (200, {"choices": [{"message": {"content": "   "}}]}),
                CHAIN[1]: _ok(),
            }
        )

        result = await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert result.text == "تمام يا فندم"
        assert result.failures[0].reason == "empty completion"

    async def test_reasoning_model_starved_of_tokens_is_flagged_as_config(
        self, mock_client, providers
    ) -> None:
        """A reasoning model given too small a budget returns null content.

        The body is a perfectly valid 200 with ``finish_reason: length`` — the
        trace consumed every token. Reported as a plain "empty completion" this
        is indistinguishable from a model that had nothing to say, and the chain
        would silently skip the primary on every single message.
        """
        client, _ = mock_client(
            {
                CHAIN[0]: (
                    200,
                    {
                        "choices": [
                            {"message": {"content": None, "reasoning_content": "..."},
                             "finish_reason": "length"}
                        ]
                    },
                ),
                CHAIN[1]: _ok(),
            }
        )

        result = await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert result.text == "تمام يا فندم"
        assert "max_tokens" in result.failures[0].reason
        assert "LLM_MAX_TOKENS" in result.failures[0].reason

    async def test_transport_error_falls_through(self, mock_client, providers) -> None:
        """A connection failure moves on to the next model rather than raising."""
        client, _ = mock_client(
            {
                CHAIN[0]: httpx.ConnectError("connection refused"),
                CHAIN[1]: _ok(),
            }
        )

        result = await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert result.text == "تمام يا فندم"
        assert "transport error" in result.failures[0].reason

    async def test_malformed_json_falls_through(self, mock_client, providers) -> None:
        """A non-JSON body is a failure of that model only."""
        client, _ = mock_client(
            {
                CHAIN[0]: httpx.Response(200, text="<html>gateway</html>"),
                CHAIN[1]: _ok(),
            }
        )

        result = await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert result.text == "تمام يا فندم"
        assert result.failures[0].reason == "response was not JSON"

    async def test_all_models_failing_raises_with_every_reason(self, mock_client, providers) -> None:
        """Exhausting the chain raises, naming each attempt so logs are diagnosable."""
        client, _ = mock_client(
            {
                CHAIN[0]: (500, {"error": "boom"}),
                CHAIN[1]: httpx.ConnectError("dns failure"),
            }
        )

        with pytest.raises(LLMError) as excinfo:
            await chat_completion(MESSAGES, models=CHAIN, client=client)

        assert [f.model for f in excinfo.value.failures] == CHAIN
        assert "500" in excinfo.value.failures[0].reason
        assert "dns failure" in excinfo.value.failures[1].reason


class TestRequestShape:
    """What actually goes over the wire."""

    async def test_request_carries_auth_and_prompt(self, mock_client, providers) -> None:
        """The system prompt reaches the provider, authenticated."""
        client, calls = mock_client({CHAIN[0]: _ok()})
        messages = [
            {"role": "system", "content": "أنت مساعد"},
            {"role": "user", "content": "مرحبا"},
        ]

        await chat_completion(messages, models=CHAIN[:1], client=client)

        request = calls[0]
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"].startswith("Bearer ")
        assert json.loads(request.content)["messages"] == messages

    async def test_list_content_parts_are_joined(self, mock_client, providers) -> None:
        """Some providers return content as parts rather than a string."""
        client, _ = mock_client(
            {
                CHAIN[0]: (
                    200,
                    {"choices": [{"message": {"content": [{"text": "أهلاً "}, {"text": "بيك"}]}}]},
                )
            }
        )

        result = await chat_completion(MESSAGES, models=CHAIN[:1], client=client)

        assert result.text == "أهلاً بيك"
