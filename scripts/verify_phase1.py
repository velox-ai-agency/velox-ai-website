"""Phase 1 verification: DB + Redis connectivity through the app's own stack.

Run with:  python3 scripts/verify_phase1.py
Requires:  asyncpg, redis (pip install asyncpg redis) — falls back to raw
           socket checks if they're not installed.
"""
import asyncio
import os
import pathlib
import socket
import sys

# --- Bootstrap: re-exec under the project venv if deps aren't importable ---
PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
        import redis  # noqa: F401
    except ImportError:
        os.execv(str(VENV_PY), [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]])

DB_HOST, DB_PORT = "localhost", 5432
REDIS_HOST, REDIS_PORT = "localhost", 6379


def check_port(host: str, port: int, label: str) -> bool:
    """TCP-level reachability check (no dependencies)."""
    try:
        with socket.create_connection((host, port), timeout=3):
            print(f"[OK]   {label}: TCP {host}:{port} reachable")
            return True
    except OSError as e:
        print(f"[FAIL] {label}: TCP {host}:{port} unreachable — {e}")
        return False


async def check_postgres() -> bool:
    """Connect with asyncpg (same driver the app uses) and run SELECT 1."""
    import asyncpg

    conn = await asyncpg.connect(
        host=DB_HOST, port=DB_PORT,
        user="velox_user", password="velox_pass", database="velox_ai",
    )
    try:
        val = await conn.fetchval("SELECT 1")
        assert val == 1
        print("[OK]   Postgres: SELECT 1 via asyncpg —", val)

        avail = await conn.fetchval(
            "SELECT default_version FROM pg_available_extensions WHERE name='vector'"
        )
        if avail:
            print(f"[OK]   Postgres: pgvector available (v{avail})")
        else:
            print("[FAIL] Postgres: pgvector extension NOT available")
            return False

        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        ver = await conn.fetchval("SELECT extversion FROM pg_extension WHERE extname='vector'")
        print(f"[OK]   Postgres: vector extension enabled (v{ver})")
        return True
    finally:
        await conn.close()


async def check_redis() -> bool:
    """Connect with redis-py (same client the app uses) and PING."""
    from redis import asyncio as aioredis

    r = aioredis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
    try:
        pong = await r.ping()
        assert pong is True
        print("[OK]   Redis: PING → PONG")
        info = await r.info("server")
        print(f"[OK]   Redis: version {info.get('redis_version')}")
        return True
    finally:
        await r.aclose()


async def main() -> int:
    print("=== Velox-AI Phase 1 verification ===\n")

    ok = True
    ok &= check_port(DB_HOST, DB_PORT, "Postgres")
    ok &= check_port(REDIS_HOST, REDIS_PORT, "Redis")
    if not ok:
        print("\nBasic TCP checks failed — are the containers running and ports mapped?")
        return 1

    print()
    try:
        ok &= await check_postgres()
    except ImportError:
        print("[SKIP] asyncpg not installed — run: pip install asyncpg")
        ok = False
    except Exception as e:
        print(f"[FAIL] Postgres check error: {e}")
        ok = False

    try:
        ok &= await check_redis()
    except ImportError:
        print("[SKIP] redis not installed — run: pip install redis")
        ok = False
    except Exception as e:
        print(f"[FAIL] Redis check error: {e}")
        ok = False

    print("\n=== " + ("ALL CHECKS PASSED — Phase 1 verified ✅" if ok else "CHECKS FAILED ❌") + " ===")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
