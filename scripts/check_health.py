"""Smoke-test the /health endpoint through the ASGI app.

Run with: python3 scripts/check_health.py
"""
import asyncio
import os
import pathlib
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import fastapi  # noqa: F401
    except ImportError:
        os.execv(str(VENV_PY), [str(VENV_PY), str(pathlib.Path(__file__).resolve())])


async def main() -> int:
    from httpx import ASGITransport, AsyncClient

    from app.core.redis import close_redis
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")

    print("=== /health smoke test ===\n")
    print(f"HTTP {response.status_code}")
    body = response.json()
    print(f"status: {body['status']}")
    for name, value in body["checks"].items():
        print(f"  {name}: {value}")

    await close_redis()

    ok = response.status_code == 200 and body["status"] == "ok"
    print("\n=== " + ("PASS ✅" if ok else "FAIL ❌") + " ===")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
