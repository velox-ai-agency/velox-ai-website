"""Database migration helper.

Run with no arguments to bootstrap the schema from scratch:
    1. drop every table
    2. autogenerate the initial migration from the models
    3. ensure that migration enables the pgvector extension
    4. apply it
    5. report the applied revision

With arguments it wraps the alembic CLI:
    python3 scripts/db_migrate.py revision "add widget table"
    python3 scripts/db_migrate.py upgrade
    python3 scripts/db_migrate.py current
    python3 scripts/db_migrate.py history
    python3 scripts/db_migrate.py reset
"""
import asyncio
import os
import pathlib
import subprocess
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
ALEMBIC = PROJECT_ROOT / ".venv" / "bin" / "alembic"
VERSIONS_DIR = PROJECT_ROOT / "alembic" / "versions"

# knowledge_base.embedding is a pgvector column, so the extension must exist
# before the migration creates that table. On a fresh database it never does.
VECTOR_EXTENSION_SNIPPET = """
    # pgvector must exist before the knowledge_base table is created.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
"""


def _ensure_venv() -> None:
    """Re-exec under the project venv when running on the system interpreter."""
    if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
        os.execv(str(VENV_PY), [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]])


def run_alembic(*args: str) -> int:
    """Run the alembic CLI from the project root."""
    cmd = [str(ALEMBIC), *args]
    print(f"  $ {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(PROJECT_ROOT), capture_output=True, text=True)
    for line in ((result.stdout or "") + (result.stderr or "")).strip().splitlines():
        print("     ", line)
    return result.returncode


async def drop_all_tables() -> None:
    """Drop every table in the application schema."""
    _ensure_venv()
    from app.core.database import Base, engine
    from app.models import (  # noqa: F401 - register models on Base.metadata
        Conversation,
        KnowledgeBase,
        Message,
        PromptTemplate,
        Tenant,
    )

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()
    print("   dropped all tables")


def patch_latest_migration_for_pgvector() -> bool:
    """Insert the pgvector extension statement into the newest migration.

    Returns:
        True if the snippet was inserted, False if it was already present.
    """
    migrations = sorted(VERSIONS_DIR.glob("*.py"), key=lambda p: p.stat().st_mtime)
    if not migrations:
        print("   no migration files found to patch")
        return False

    newest = migrations[-1]
    source = newest.read_text(encoding="utf-8")
    if "CREATE EXTENSION IF NOT EXISTS vector" in source:
        print(f"   {newest.name} already enables pgvector")
        return False

    marker = "def upgrade() -> None:"
    docstring_end = source.find('"""', source.find(marker) + len(marker))
    insert_at = docstring_end + 3 if docstring_end != -1 else source.find(marker) + len(marker)
    patched = source[:insert_at] + VECTOR_EXTENSION_SNIPPET + source[insert_at:]
    newest.write_text(patched, encoding="utf-8")
    print(f"   patched {newest.name} to enable the pgvector extension")
    return True


async def bootstrap() -> int:
    """Build the schema from scratch and record it as the initial migration."""
    print("=== Bootstrapping the database schema ===\n")

    print("[1/4] Dropping existing tables")
    await drop_all_tables()

    print("\n[2/4] Autogenerating the initial migration")
    # Clear previously generated revisions so the baseline is a single file
    # rather than a chain of half-applied attempts.
    removed = 0
    for stale in VERSIONS_DIR.glob("*.py"):
        stale.unlink()
        removed += 1
    if removed:
        print(f"   removed {removed} existing revision file(s)")

    if run_alembic("revision", "--autogenerate", "-m", "initial schema") != 0:
        print("   autogenerate failed")
        return 1

    print("\n[3/4] Ensuring pgvector is enabled by the migration")
    patch_latest_migration_for_pgvector()

    print("\n[4/4] Applying migrations")
    if run_alembic("upgrade", "head") != 0:
        return 1

    print("\n=== Bootstrap complete ===")
    return 0


def main() -> int:
    if len(sys.argv) == 1:
        return asyncio.run(bootstrap())

    command = sys.argv[1]
    if command == "reset":
        asyncio.run(drop_all_tables())
        return 0
    if command == "revision":
        message = sys.argv[2] if len(sys.argv) > 2 else "migration"
        return run_alembic("revision", "--autogenerate", "-m", message)
    if command == "upgrade":
        return run_alembic("upgrade", sys.argv[2] if len(sys.argv) > 2 else "head")
    if command in {"current", "history"}:
        return run_alembic(command)

    print(f"unknown command: {command}")
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
