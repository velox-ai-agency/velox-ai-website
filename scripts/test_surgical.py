"""Test surgical case against 9Router with full SSE capture."""

import json
import os
import sys

import httpx

# The router's key is a secret, so it is read from the environment rather than
# committed. Set SURGICAL_ROUTER_API_KEY before running.
ROUTER_URL = os.environ.get("SURGICAL_ROUTER_URL", "http://127.0.0.1:20128/v1/messages")


def test_model(model: str, max_tokens: int = 1000):
    headers = {
        "Content-Type": "application/json",
        "x-api-key": os.environ["SURGICAL_ROUTER_API_KEY"],
        "anthropic-version": "2023-06-01",
    }
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": "You are a surgical consultant. Reply in Arabic with English medical terms. Be concise and direct."},
            {"role": "user", "content": "45-year-old male, acute RIF pain, WBC 15K, rebound tenderness. What is the differential diagnosis?"}
        ],
    }

    full_text = ""
    with httpx.stream("POST", ROUTER_URL, headers=headers, json=payload, timeout=60) as resp:
        for line in resp.iter_lines():
            if line.startswith("data:"):
                data_str = line[5:].strip()
                if not data_str:
                    continue
                try:
                    data = json.loads(data_str)
                    if data.get("type") == "content_block_delta":
                        delta = data.get("delta", {})
                        if delta.get("type") == "text_delta":
                            full_text += delta.get("text", "")
                except json.JSONDecodeError:
                    pass

    return full_text


if __name__ == "__main__":
    if not os.environ.get("SURGICAL_ROUTER_API_KEY"):
        sys.exit("Set SURGICAL_ROUTER_API_KEY (the key is no longer hardcoded).")
    model = sys.argv[1] if len(sys.argv) > 1 else "gemini/gemini-3.6-flash"
    max_tokens = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    print(f"\n=== {model} (max_tokens={max_tokens}) ===")
    response = test_model(model, max_tokens=max_tokens)
    print(response)
    print("=== END ===\n")
