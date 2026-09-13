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
    groq_whisper_model: str = Field(
        default="whisper-large-v3",
        description="Groq Whisper model"
    )

    # Telegram
    telegram_bot_token: str = Field(default="", description="Telegram bot token")
    telegram_webhook_secret: str = Field(
        default="", description="Telegram webhook secret"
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

    # Tenancy
    default_tenant_slug: str = Field(
        default="default",
        description="Tenant used when an inbound message has no channel binding yet",
    )


    # Embeddings
    embedding_dimension: int = Field(default=1536, description="Embedding vector dimension")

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


settings = Settings()
