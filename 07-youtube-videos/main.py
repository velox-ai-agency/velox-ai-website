"""Generate a Seedance 2.5 video through the official Higgsfield Python SDK.

Submits one text-to-video request and waits for the terminal state, then prints
the generated video URL. Anything other than a completed request with a video
URL is reported as a failure and exits non-zero — the script never reports
success for a failed, canceled, or moderated request.

Credentials are read from ``HF_KEY`` in ``.env.local`` (``KEY_ID:KEY_SECRET``)
at runtime. The value is never printed, logged, or committed; the SDK sends it
as a server-side ``Authorization`` header.

Usage:
    python main.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

MODEL = "bytedance/seedance-2.5/text-to-video"
ENV_FILE = Path(__file__).resolve().parent / ".env.local"

ARGUMENTS: dict[str, Any] = {
    "prompt": "A cinematic scene at sunset",
    "duration": 5,
    "resolution": "720p",
    "aspect_ratio": "16:9",
    "output_format": "mp4",
    "generate_audio": True,
}


def load_credentials() -> None:
    """Load ``HF_KEY`` from .env.local, checking shape without exposing it."""
    load_dotenv(ENV_FILE)

    key = os.environ.get("HF_KEY", "").strip()
    if not key:
        sys.exit(f"HF_KEY is not set. Add HF_KEY=KEY_ID:KEY_SECRET to {ENV_FILE}.")
    if ":" not in key or key.startswith(":"):
        sys.exit(f"HF_KEY in {ENV_FILE} is not in KEY_ID:KEY_SECRET format.")


def _first_url(node: Any) -> str | None:
    """Return the first http(s) URL in a string, list, or ``{"url": ...}`` node."""
    if isinstance(node, str):
        return node if node.startswith(("http://", "https://")) else None

    if isinstance(node, list):
        for item in node:
            url = _first_url(item)
            if url:
                return url

    if isinstance(node, dict):
        for key in ("url", "video_url", "uri"):
            value = node.get(key)
            if isinstance(value, str) and value.startswith(("http://", "https://")):
                return value

    return None


def extract_video_url(result: Any) -> str | None:
    """Find the generated video URL in a completed result payload.

    The model reference documents the file in the ``video`` field, but that
    field may hold a bare URL, one object, or a list of objects, so the
    plausible containers are walked rather than one shape being assumed.
    """
    if not isinstance(result, dict):
        return None

    for key in ("video", "videos", "output", "result", "results"):
        url = _first_url(result.get(key))
        if url:
            return url

    return None


def main() -> int:
    """Submit the request, wait for it to finish, and print the video URL."""
    load_credentials()

    import higgsfield_client
    from higgsfield_client.exceptions import (
        CredentialsMissedError,
        HiggsfieldClientError,
    )
    from higgsfield_client.types_ import (
        NSFW,
        Cancelled,
        Completed,
        Failed,
        InProgress,
        Queued,
        Status,
    )

    state: dict[str, Any] = {"request_id": None, "final": None}

    def on_enqueue(request_id: str) -> None:
        state["request_id"] = request_id
        print(f"Enqueued {MODEL} (request {request_id})", flush=True)

    def on_queue_update(status: Status) -> None:
        if not isinstance(status, (Queued, InProgress)):
            print(f"Status: {type(status).__name__}", flush=True)
        if isinstance(status, (Completed, Failed, Cancelled, NSFW)):
            state["final"] = status

    try:
        result = higgsfield_client.subscribe(
            MODEL,
            arguments=ARGUMENTS,
            on_enqueue=on_enqueue,
            on_queue_update=on_queue_update,
        )
    except KeyboardInterrupt:
        request_id = state["request_id"]
        if request_id:
            try:
                higgsfield_client.cancel(request_id=request_id)
                print(f"Canceled request {request_id}", file=sys.stderr)
            except HiggsfieldClientError as exc:
                print(f"Interrupted; cancel of {request_id} failed: {exc}", file=sys.stderr)
        else:
            print("Interrupted before the request was enqueued", file=sys.stderr)
        return 130
    except CredentialsMissedError:
        sys.exit(f"Higgsfield credentials missing. Check HF_KEY in {ENV_FILE}.")
    except HiggsfieldClientError as exc:
        print(f"Higgsfield request failed: {exc}", file=sys.stderr)
        return 1

    final = state["final"]
    if isinstance(final, Failed):
        print("Generation failed: the request did not complete.", file=sys.stderr)
        return 1
    if isinstance(final, Cancelled):
        print("Generation canceled by Higgsfield before completion.", file=sys.stderr)
        return 1
    if isinstance(final, NSFW):
        print("Generation blocked: the request was flagged by moderation.", file=sys.stderr)
        return 1
    if not isinstance(final, Completed):
        print("Generation did not reach a completed state.", file=sys.stderr)
        return 1

    video_url = extract_video_url(result)
    if not video_url:
        print("Request completed but carried no video URL. Payload:", file=sys.stderr)
        print(result, file=sys.stderr)
        return 1

    print(f"Completed request {state['request_id']}", flush=True)
    print(video_url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
