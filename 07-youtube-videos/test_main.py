"""Zero-credit verification of the Seedance 2.5 example.

Stubs the Higgsfield SDK so the real code path in ``main.py`` — status
handling, URL extraction, exit codes — is exercised without submitting a
generation request. Nothing here touches the network or consumes credits.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import higgsfield_client
import pytest
from higgsfield_client.types_ import NSFW, Cancelled, Completed, Failed

sys.path.insert(0, str(Path(__file__).resolve().parent))

import main

VIDEO_URL = "https://example.invalid/seedance/clip.mp4"


def _stub_subscribe(monkeypatch: pytest.MonkeyPatch, final: Any, result: Any) -> list[dict]:
    """Replace the SDK entry point with one that replays a terminal status."""
    calls: list[dict] = []

    def fake_subscribe(application, arguments, *, on_enqueue=None, on_queue_update=None):
        calls.append({"application": application, "arguments": arguments})
        on_enqueue("req-test-123")
        on_queue_update(final)
        return result

    monkeypatch.setattr(higgsfield_client, "subscribe", fake_subscribe)
    return calls


@pytest.fixture(autouse=True)
def _credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the example at a throwaway env file, never the real key."""
    env_file = tmp_path / ".env.local"
    env_file.write_text("HF_KEY=test-key-id:test-key-secret\n")
    monkeypatch.setattr(main, "ENV_FILE", env_file)
    monkeypatch.delenv("HF_KEY", raising=False)


def test_completed_request_prints_video_url(monkeypatch, capsys) -> None:
    calls = _stub_subscribe(
        monkeypatch,
        Completed(),
        {"status": "completed", "video": {"url": VIDEO_URL}},
    )

    assert main.main() == 0

    out = capsys.readouterr().out
    assert VIDEO_URL in out
    assert "req-test-123" in out
    assert calls[0]["application"] == "bytedance/seedance-2.5/text-to-video"
    assert calls[0]["arguments"] == {
        "prompt": "A cinematic scene at sunset",
        "duration": 5,
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "output_format": "mp4",
        "generate_audio": True,
    }


@pytest.mark.parametrize(
    "final",
    [Failed(), Cancelled(), NSFW()],
    ids=["failed", "cancelled", "moderated"],
)
def test_non_completed_request_never_claims_success(monkeypatch, capsys, final) -> None:
    _stub_subscribe(monkeypatch, final, {"status": "failed", "error": "Generation failed"})

    assert main.main() != 0

    captured = capsys.readouterr()
    assert VIDEO_URL not in captured.out
    assert "Completed request" not in captured.out
    assert captured.err.strip() != ""


def test_completed_without_video_url_is_a_failure(monkeypatch, capsys) -> None:
    _stub_subscribe(monkeypatch, Completed(), {"status": "completed", "video": {}})

    assert main.main() != 0

    captured = capsys.readouterr()
    assert VIDEO_URL not in captured.out
    assert "Completed request" not in captured.out
    assert "no video URL" in captured.err


@pytest.mark.parametrize(
    "payload",
    [
        {"video": VIDEO_URL},
        {"video": {"url": VIDEO_URL}},
        {"video": [{"url": VIDEO_URL}]},
        {"videos": [{"video_url": VIDEO_URL}]},
        {"output": {"uri": VIDEO_URL}},
    ],
    ids=["bare", "object", "list", "videos_key", "output_key"],
)
def test_url_extraction_shapes(payload: dict) -> None:
    assert main.extract_video_url(payload) == VIDEO_URL


def test_url_extraction_returns_none_for_empty_payloads() -> None:
    assert main.extract_video_url({}) is None
    assert main.extract_video_url({"video": {}}) is None
    assert main.extract_video_url({"video": "not-a-url"}) is None
    assert main.extract_video_url(None) is None


def test_missing_credentials_stop_before_submitting(tmp_path, monkeypatch) -> None:
    empty_env = tmp_path / "empty.env"
    empty_env.write_text("")
    monkeypatch.setattr(main, "ENV_FILE", empty_env)
    monkeypatch.delenv("HF_KEY", raising=False)

    def fail_subscribe(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("submitted a request without credentials")

    monkeypatch.setattr(higgsfield_client, "subscribe", fail_subscribe)

    with pytest.raises(SystemExit) as excinfo:
        main.main()
    assert excinfo.value.code != 0


def test_malformed_credentials_stop_before_submitting(tmp_path, monkeypatch) -> None:
    bad_env = tmp_path / "bad.env"
    bad_env.write_text("HF_KEY=no-separator-here\n")
    monkeypatch.setattr(main, "ENV_FILE", bad_env)
    monkeypatch.delenv("HF_KEY", raising=False)

    with pytest.raises(SystemExit) as excinfo:
        main.main()
    assert excinfo.value.code != 0


def test_api_error_is_reported_not_swallowed(monkeypatch, capsys) -> None:
    from higgsfield_client.exceptions import HiggsfieldClientError

    def boom(*args, **kwargs):
        raise HiggsfieldClientError("not_enough_credits")

    monkeypatch.setattr(higgsfield_client, "subscribe", boom)

    assert main.main() == 1
    assert "not_enough_credits" in capsys.readouterr().err
