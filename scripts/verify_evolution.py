"""Verify the Evolution API database was created by docker/init-db.sql."""
import asyncio
import pathlib
import os
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        os.execv(str(VENV_PY), [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]])


async def main() -> int:
    import asyncpg

    # Credentials come from the environment. The defaults match the local
    # docker-compose stack, where docker/init-db.sql creates this role on first
    # boot — that file cannot read the environment, so the value must live there.
    # Any real deployment sets these explicitly.
    print("=== Evolution API database check ===\n")
    try:
        conn = await asyncpg.connect(
            host=os.environ.get("EVOLUTION_DB_HOST", "localhost"),
            port=int(os.environ.get("EVOLUTION_DB_PORT", "5432")),
            user=os.environ.get("EVOLUTION_DB_USER", "evolution"),
            password=os.environ.get("EVOLUTION_DB_PASSWORD", "evolutionpass2026"),
            database=os.environ.get("EVOLUTION_DB_NAME", "evolution"),
        )
    except Exception as e:
        print(f"[FAIL] Cannot connect to 'evolution' DB as user 'evolution': {e}")
        print("\n       The init-db.sql may not have run (it only executes on a fresh")
        print("       postgres_data volume). Fix: docker compose down -v && docker compose up -d")
        return 1

    try:
        tables = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
        )
        print(f"[OK]   Connected to 'evolution' DB as user 'evolution'")
        print(f"[OK]   Tables created by Evolution API: {len(tables)}")
        for t in tables[:15]:
            print(f"         - {t['tablename']}")
        if len(tables) > 15:
            print(f"         ... and {len(tables) - 15} more")
        if not tables:
            print("[WARN] No tables yet — Evolution may still be booting.")
    finally:
        await conn.close()

    print("\n=== Evolution DB check complete ===")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
