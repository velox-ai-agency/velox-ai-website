"""Pydantic schemas for inbound webhook payloads.

Only the fields Velox-AI acts on are modelled; unknown fields are tolerated so a
platform adding fields upstream never breaks ingestion.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class InboundMessage(BaseModel):
    """A normalized inbound message, channel-agnostic.

    This is the shape buffered in Redis and persisted by the worker, so it stays
    free of channel-specific nesting.
    """

    channel: str = Field(description="Source channel: telegram, whatsapp, or evolution")
    peer: str = Field(description="Channel-side user id (chat id, phone, or remoteJid)")
    text: str = Field(default="", description="Message text; empty for media-only messages")
    sender_name: str | None = Field(default=None, description="Display name, if provided")
    message_id: str | None = Field(default=None, description="Upstream message identifier")
    media_type: str | None = Field(
        default=None, description="Media kind such as voice or image, if any"
    )
    raw: dict[str, Any] = Field(
        default_factory=dict, description="Original channel payload for audit/debugging"
    )


class TelegramChat(BaseModel):
    """The chat a Telegram message arrived in."""

    model_config = ConfigDict(extra="allow")

    id: int
    type: str | None = None
    first_name: str | None = None
    username: str | None = None


class TelegramUser(BaseModel):
    """The Telegram user who sent a message."""

    model_config = ConfigDict(extra="allow")

    id: int
    first_name: str | None = None
    username: str | None = None


class TelegramVoice(BaseModel):
    """A Telegram voice note, transcribed in Phase 4."""

    model_config = ConfigDict(extra="allow")

    file_id: str
    duration: int | None = None
    mime_type: str | None = None


class TelegramMessage(BaseModel):
    """A Telegram message object (subset)."""

    model_config = ConfigDict(extra="allow")

    message_id: int
    chat: TelegramChat
    from_: TelegramUser | None = Field(default=None, alias="from")
    text: str | None = None
    voice: TelegramVoice | None = None
    audio: TelegramVoice | None = None
    caption: str | None = None


class TelegramCallbackQuery(BaseModel):
    """A Telegram button tap.

    Arrives as its own update type rather than as a message, which is why the
    bot's menu buttons need a branch of their own: nothing about a tap looks
    like a customer typing.

    ``message`` is required in practice — it is the message the keyboard is
    attached to, and its ``chat.id`` is where the answer has to go. A tap whose
    message Telegram declines to include cannot be answered at all, so it is
    left to fail validation and be logged rather than half-handled here.
    """

    model_config = ConfigDict(extra="allow")

    id: str
    from_: TelegramUser | None = Field(default=None, alias="from")
    message: TelegramMessage
    data: str | None = None


class TelegramUpdate(BaseModel):
    """A Telegram webhook update (subset)."""

    model_config = ConfigDict(extra="allow")

    update_id: int
    message: TelegramMessage | None = None
    edited_message: TelegramMessage | None = None
    callback_query: TelegramCallbackQuery | None = None


class EvolutionKey(BaseModel):
    """Evolution API message key."""

    model_config = ConfigDict(extra="allow")

    remoteJid: str
    fromMe: bool = False
    id: str | None = None


class EvolutionMessageContent(BaseModel):
    """Evolution API message body — text lands in one of several keys."""

    model_config = ConfigDict(extra="allow")

    conversation: str | None = None
    extendedTextMessage: dict[str, Any] | None = None
    audioMessage: dict[str, Any] | None = None
    imageMessage: dict[str, Any] | None = None


class EvolutionMessageData(BaseModel):
    """The ``data`` object of an Evolution API ``messages.upsert`` event."""

    model_config = ConfigDict(extra="allow")

    key: EvolutionKey
    pushName: str | None = None
    message: EvolutionMessageContent | None = None
    messageType: str | None = None


class EvolutionWebhook(BaseModel):
    """An Evolution API webhook payload."""

    model_config = ConfigDict(extra="allow")

    event: str | None = None
    instance: str | None = None
    data: EvolutionMessageData | None = None
