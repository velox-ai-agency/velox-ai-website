"""Structured logging.

Emit one JSON object per line so logs can be shipped straight to Loki or
CloudWatch without a parser, while keeping a human-readable console mode for
local development.

Usage::

    from app.core.logging import configure_logging

    configure_logging()
"""

import json
import logging
import sys
from typing import Any

# Attributes present on every LogRecord; anything else was supplied via `extra`
# and is worth emitting as a structured field.
_RESERVED_ATTRIBUTES = frozenset(
    {
        "args", "asctime", "created", "exc_info", "exc_text", "filename",
        "funcName", "levelname", "levelno", "lineno", "module", "msecs",
        "message", "msg", "name", "pathname", "process", "processName",
        "relativeCreated", "stack_info", "thread", "threadName", "taskName",
    }
)


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        """Format a record as JSON.

        Args:
            record: The log record to render.

        Returns:
            A JSON string with timestamp, level, logger, message, and any extra
            fields the caller attached.
        """
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        for key, value in record.__dict__.items():
            if key not in _RESERVED_ATTRIBUTES and not key.startswith("_"):
                payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO", json_output: bool = True) -> None:
    """Configure the root logger for the application.

    Args:
        level: Root log level name, e.g. ``INFO`` or ``DEBUG``.
        json_output: Emit JSON lines when True, human-readable text when False.
    """
    handler = logging.StreamHandler(sys.stdout)
    if json_output:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-7s %(name)s — %(message)s")
        )

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    # httpx logs every request at INFO, and it logs the full URL. Telegram's bot
    # token is part of the URL path, so at INFO every outbound message writes a
    # live credential into the log file. The request outcome is already logged
    # by app.services.channels with the token left out, so nothing is lost by
    # muting this — and the same applies to any future provider that puts a
    # secret in a query string.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    # uvicorn installs its own handlers; let records flow to the root logger so
    # everything shares one format.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
