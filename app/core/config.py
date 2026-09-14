"""Application configuration using Pydantic BaseSettings."""

from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://velox_user:velox_pass@localhost:5432/velox_ai",
        description="Async PostgreSQL connection string"
    )

    # Redis
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection string"
    )

    # OpenRouter
    openrouter_api_key: str = Field(default="", description="OpenRouter API key")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        description="OpenRouter API base URL"
    )

    # NVIDIA (second provider — gives the chain real redundancy)
    nvidia_api_key: str = Field(default="", description="NVIDIA API key")
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        description="NVIDIA API base URL"
    )

    # LLM fallback chain
    llm_default_provider: str = Field(
        default="openrouter",
        description="Provider for chain entries with no 'provider:' qualifier",
    )
    llm_models: list[str] = Field(
        default=[
            "nvidia:moonshotai/kimi-k3",
            "nvidia:nvidia/nemotron-3-ultra-550b-a55b",
            "google/gemini-2.5-flash",
            "anthropic/claude-haiku-4.5",
        ],
        description="Ordered model fallback chain; the first is primary. An entry "
        "may be provider-qualified as 'provider:model' (e.g. 'nvidia:moonshotai/kimi-k3'); "
        "a bare id targets LLM_DEFAULT_PROVIDER. Every id must exist in its "
        "provider's catalogue — a typo fails on every message while the chain "
        "quietly hides it, so scripts/verify_phase3.py validates each entry. "
        "Set as JSON in the environment, e.g. LLM_MODELS='[\"a\",\"nvidia:b\"]'",
    )
    llm_timeout_seconds: float = Field(
        default=90.0,
        description="Per-request timeout when calling the model. Measured "
        "latency for Arabic replies on the NVIDIA-hosted models runs 27-47s, so "
        "a 30s default silently killed every real call.",
    )
    llm_max_tokens: int = Field(
        default=1200,
        description="Max tokens per reply. This cap covers a reasoning model's "
        "trace as well as its answer, and a model starved here returns a valid "
        "200 with null content — so it is deliberately generous. Unused tokens "
        "cost nothing; a truncated reply costs a customer.",
    )
    llm_temperature: float = Field(default=0.3, description="Sampling temperature")
    conversation_history_limit: int = Field(
        default=20, description="How many prior messages to include as context"
    )

    # Groq
    groq_api_key: str = Field(default="", description="Groq API key for Whisper STT")
    groq_base_url: str = Field(
        default="https://api.groq.com/openai/v1",
        description="Groq API base URL. Groq serves an OpenAI-compatible API, so "
        "it is registered as a provider alongside OpenRouter and NVIDIA rather "
        "than being special-cased by the transcription client."
    )
    groq_whisper_model: str = Field(
        default="whisper-large-v3",
        description="Groq Whisper model"
    )

    # Speech to text. Voice notes are a large share of WhatsApp traffic in Egypt,
    # and before this existed they reached the worker as an empty turn — see
    # app.services.transcription.
    stt_enabled: bool = Field(
        default=True, description="Transcribe inbound voice notes"
    )
    stt_language: str = Field(
        default="ar",
        description="Language forced for transcription. Whisper auto-detects, "
        "but a short Egyptian-Arabic clip gives it little to work with and it "
        "occasionally lands on the wrong language entirely; naming the language "
        "is both more accurate and faster than detection.",
    )
    stt_timeout_seconds: float = Field(
        default=30.0,
        description="Timeout for fetching and transcribing one voice note. "
        "Deliberately separate from and far shorter than LLM_TIMEOUT_SECONDS: a "
        "provider that has stopped responding must not consume the budget the "
        "reply itself needs.",
    )
    stt_max_audio_bytes: int = Field(
        default=20_000_000,
        description="Largest voice note to send for transcription. Groq caps "
        "uploads, so this refuses an oversized file with a named error rather "
        "than spending the round-trip to earn a 413.",
    )
    voice_failed_text: str = Field(
        default="معلش، مقدرتش أسمع الرسالة الصوتية. ممكن تكتبلي طلبك؟",
        description="Sent when a voice note could not be transcribed and the "
        "customer's burst carries nothing else usable. States no business fact, "
        "since it is sent without consulting the knowledge base.",
    )
    unsupported_media_text: str = Field(
        default="معلش، مقدرتش أقرا الرسالة دي. ممكن تكتبلي طلبك؟",
        description="Sent when a burst carries only media the worker has no path "
        "for — today that is an image, which Evolution delivers and nothing "
        "reads. Separate from VOICE_FAILED_TEXT because that one says the voice "
        "note could not be heard, and saying that to someone who sent a picture "
        "would be a lie about what happened. States no business fact, for the "
        "same reason as the acknowledgement.",
    )

    # Telegram
    telegram_bot_token: str = Field(default="", description="Telegram bot token")
    telegram_webhook_secret: str = Field(
        default="", description="Telegram webhook secret"
    )
    telegram_tenant_slug: str = Field(
        default="",
        description=(
            "Tenant this deployment's Telegram bot answers for. A bot is one "
            "channel identity serving one tenant, so this is configuration "
            "rather than per-message state. Empty falls back to "
            "default_tenant_slug."
        ),
    )

    # Evolution API
    evolution_api_url: str = Field(
        default="http://localhost:8080",
        description="Evolution API base URL"
    )
    evolution_api_key: str = Field(
        default="", description="Evolution API key"
    )
    evolution_instance_name: str = Field(
        default="velox_instance",
        description="Evolution API instance name"
    )
    evolution_webhook_secret: str = Field(
        default="",
        description="Shared secret Evolution must send in the X-Webhook-Secret "
        "header. Telegram authenticates its webhook itself; Evolution does not, "
        "so without this the endpoint accepts forged inbound messages from "
        "anyone who learns the URL — and the payload names the sender, so a "
        "forger picks which customer the bot replies to. Configure it in "
        "Evolution's webhook.headers. Empty disables the check, which the "
        "application logs a warning about at startup."
    )

    # Meta
    meta_app_id: str = Field(default="", description="Meta App ID")
    meta_app_secret: str = Field(default="", description="Meta App Secret")
    meta_access_token: str = Field(default="", description="Meta access token")
    meta_phone_number_id: str = Field(default="", description="Meta phone number ID")
    meta_verify_token: str = Field(default="", description="Meta webhook verify token")

    # ARQ
    arq_queue_name: str = Field(default="velox_default", description="ARQ queue name")

    # Debouncing
    debounce_seconds: float = Field(
        default=2.5,
        description="Seconds to buffer rapid messages from one user before flushing",
    )
    buffer_ttl_seconds: int = Field(
        default=300,
        description="Safety TTL on debounce buffers so orphans cannot accumulate",
    )

    # Perceived latency. The model chain takes 30-60s, and a customer watching
    # silence for that long concludes the bot is dead no matter how good the
    # answer turns out to be. These control the feedback sent while it works.
    typing_refresh_seconds: float = Field(
        default=4.0,
        description=(
            "How often to re-send the typing signal. Telegram expires it after "
            "about 5 seconds, so it has to be refreshed to stay visible."
        ),
    )
    acknowledge_after_seconds: float = Field(
        default=10.0,
        description=(
            "Send a short text acknowledgement when no reply has been produced "
            "within this many seconds, so the delay is never silent."
        ),
    )
    acknowledge_text: str = Field(
        default="ثانية واحدة، بجهزلك الرد 🙏",
        description=(
            "Acknowledgement text. Kept short and non-committal: it must not "
            "state any business fact, since it is sent without consulting the "
            "knowledge base."
        ),
    )
    failure_text: str = Field(
        default="معلش، حصلت مشكلة مؤقتة عندي. هحوّلك لموظف خدمة العملاء يكمل معاك.",
        description=(
            "Sent when no reply could be produced at all. Without it, a customer "
            "who already received an acknowledgement is left waiting forever, "
            "which is worse than never having been told anything."
        ),
    )
    menu_expired_text: str = Field(
        default="القايمة اتغيرت من شوية. اكتب /start تاني وأنا أوريك الاختيارات.",
        description=(
            "Sent when a tapped menu button no longer matches the tenant's "
            "menu — the owner edited it between the keyboard being sent and "
            "the button being tapped. Naming the reason matters: silently "
            "asking a different question would look like the bot answering "
            "something nobody chose. States no business fact."
        ),
    )

    # Tenancy
    default_tenant_slug: str = Field(
        default="default",
        description="Tenant used when an inbound message has no channel binding yet",
    )

    # Customer portal. The owner reaches it through a signed link we issue — no
    # passwords, no signup, no sessions — and it exposes their knowledge base
    # and their customers' conversations, so its settings live together here
    # rather than scattered through the sections above.
    portal_enabled: bool = Field(
        default=True, description="Serve the customer portal routes"
    )
    portal_link_ttl_days: int = Field(
        default=0,
        description="Days a portal link stays valid. 0 means no expiry: the "
        "owner will bookmark the link, and a bookmark that dies is a support "
        "ticket. Revocation is per-tenant instead — rotating the tenant's "
        "portal_salt kills every link ever issued for it.",
    )
    portal_max_upload_bytes: int = Field(
        default=5_000_000,
        description="Largest uploaded price-list file to accept. Refused with a "
        "named error rather than read into memory first.",
    )
    portal_test_rate_limit_per_hour: int = Field(
        default=60,
        description="Test-your-bot calls allowed per tenant per hour. Each one "
        "costs a real model call, so an owner who leaves the page open with a "
        "stuck retry loop must not be able to burn the provider budget.",
    )
    portal_default_language: str = Field(
        default="ar",
        description="Portal language before the owner picks one: ar or en",
    )

    # Public demo chat. The showcase sites address a tenant by slug and call
    # this from the browser, making it the one route that is both
    # unauthenticated and expensive: every call is a model invocation plus an
    # embedding call for retrieval. The rate limit is the control.
    chat_rate_limit_per_hour: int = Field(
        default=40,
        description="Chat messages allowed per client IP per tenant per hour. "
        "Keeps one visitor, or one stuck retry loop, from consuming the whole "
        "demo. Not the control on spend — see chat_tenant_rate_limit_per_hour.",
    )
    chat_tenant_rate_limit_per_hour: int = Field(
        default=300,
        description="Chat messages allowed per tenant per hour across all "
        "callers. This is the one that bounds the bill: a demo link is "
        "shareable and its traffic arrives from many addresses, so a per-IP "
        "limit alone would not cap total spend. Deliberately far above what a "
        "meeting generates, so that tripping it means abuse rather than a "
        "busy afternoon.",
    )
    chat_max_message_chars: int = Field(
        default=1000,
        description="Longest accepted customer message. Bounded so a public "
        "endpoint cannot be used to push arbitrary volume into the prompt.",
    )
    cors_origins: str = Field(
        default="",
        description="Comma-separated origins allowed to call the API from a "
        "browser — the demo sites, e.g. "
        "'https://restaurant-demo.pages.dev,https://velox-re-template.pages.dev'. "
        "Empty means no cross-origin access at all, which is the safe default: "
        "the API was server-to-server before the demos existed. Held as a "
        "string rather than a list because pydantic-settings JSON-decodes list "
        "fields out of the environment, so a comma-separated value would be a "
        "startup error; parse it with cors_origin_list.",
    )

    # Embeddings / RAG
    # Both working embedding models on NVIDIA are 2048-dimensional. The column
    # width is fixed at migration time, so changing this needs a migration and a
    # full re-embed — vectors of different widths are not comparable.
    embedding_provider: str = Field(
        default="nvidia",
        description="Provider serving embeddings; must name a registered provider",
    )
    embedding_model: str = Field(
        default="nvidia/nemotron-3-embed-1b",
        description="Embedding model. Verified multilingual and the best of the "
        "two this account can reach: both rank the correct Arabic document "
        "first, but this one spreads the scores wider (0.100-0.465 against "
        "0.116-0.328), which is what leaves room for a usable floor. The other "
        "five embedding models in NVIDIA's catalogue 404 for this account. "
        "scripts/calibrate_retrieval.py re-measures this.",
    )
    embedding_dimension: int = Field(
        default=2048, description="Embedding vector dimension; must match the column"
    )
    embedding_batch_size: int = Field(
        default=32, description="How many texts to embed per request"
    )
    rag_enabled: bool = Field(
        default=True, description="Inject retrieved knowledge into the reply prompt"
    )
    rag_top_k: int = Field(default=5, description="Max knowledge chunks to retrieve")
    rag_min_score: float = Field(
        default=0.14,
        description="Minimum cosine similarity for a chunk to be injected; below "
        "it nothing is injected at all. Measured, not guessed: "
        "scripts/calibrate_retrieval.py scores 32 labelled Egyptian-Arabic "
        "queries (18 the knowledge base answers, 7 about the business that no "
        "document covers, 7 off-topic) against the live embedding model. With "
        "questions enabled: answerable 0.127-0.512, on-topic-but-uncovered "
        "0.073-0.261, off-topic 0.035-0.154. The classes OVERLAP and no floor "
        "separates them — 'التوصيل بكام؟', which the feature exists to answer, "
        "and 'عايز أفتح حساب بنكي', which no document covers, both score around "
        "0.15, inside the run-to-run band noted below. "
        "The floor that would exclude every uncovered question keeps 8 of 18 "
        "answerable ones, which is a product regression rather than a safety "
        "win, so this value sits near the bottom of the answerable band and "
        "takes the recall. "
        "The safety property is therefore NOT this number. It is the closed-book "
        "instruction in rag.build_knowledge_block, and it is checked by outcome "
        "in scripts/verify_rag.py: for a question no document answers, the bot "
        "must not state document facts. That check exists because the bot did "
        "exactly this — handed the opening hours for a bank-account question, it "
        "deflected and then quoted the hours as a closing line. "
        "Two caveats before trusting the margin. Generated questions are sampled "
        "at LLM_TEMPERATURE and embedded with their chunk, so a document's "
        "vector shifts ~0.02 between ingests and this value cannot be tuned to "
        "within that band. And it is three documents, one language, one dialect: "
        "re-run both scripts on real tenant knowledge before relying on it.",
    )
    rag_chunk_chars: int = Field(
        default=900, description="Target characters per knowledge chunk"
    )
    rag_chunk_overlap: int = Field(
        default=150, description="Characters of overlap between adjacent chunks"
    )
    rag_generate_questions: bool = Field(
        default=True,
        description="Ask a model, at ingest time, which customer questions each "
        "chunk answers, and embed those alongside it. This is the fix for the "
        "measured retrieval failure: a business writes 'التوصيل والشحن' and a "
        "customer types 'الشحن بكام؟', and nothing matches until something "
        "bridges the vocabulary. Costs one model call per chunk — paid at "
        "ingestion, which is off the request path, never at query time.",
    )
    rag_questions_per_chunk: int = Field(
        default=4,
        description="Questions to generate per chunk. More widens the vocabulary "
        "covered but dilutes the chunk's own text in the vector.",
    )
    rag_question_concurrency: int = Field(
        default=4,
        description="Chunks to generate questions for in parallel. Sequential "
        "makes a twenty-chunk import a ten-minute operation; unbounded fires "
        "twenty requests at once at a provider that rate-limits.",
    )
    rag_question_max_tokens: int = Field(
        default=600,
        description="Token budget for question generation. Generous for the same "
        "reason as LLM_MAX_TOKENS — a reasoning model spends this budget on its "
        "trace before writing anything.",
    )

    # Server
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8000, description="Server port")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", description="Logging level"
    )
    log_format: Literal["json", "console"] = Field(
        default="json",
        description="Structured JSON logs for shipping, or console text for local dev",
    )
    debug: bool = Field(default=False, description="Debug mode")

    # Security
    secret_key: str = Field(
        default="change-this-to-a-secure-random-string",
        description="Application secret key"
    )

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v.startswith(("postgresql+asyncpg://", "postgresql://")):
            raise ValueError("DATABASE_URL must start with postgresql+asyncpg:// or postgresql://")
        return v

    @field_validator("redis_url")
    @classmethod
    def validate_redis_url(cls, v: str) -> str:
        if not v.startswith("redis://"):
            raise ValueError("REDIS_URL must start with redis://")
        return v

    @property
    def sync_database_url(self) -> str:
        """Synchronous database URL for Alembic."""
        return self.database_url.replace("postgresql+asyncpg://", "postgresql://")

    @property
    def cors_origin_list(self) -> list[str]:
        """Configured CORS origins, split on commas with blanks dropped."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
