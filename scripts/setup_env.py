"""Phase 1/2 environment setup: create .venv (python3.11) and install the project.

The host's default python3 is 3.10, which does not satisfy pyproject's
``requires-python = ">=3.11"``, so the venv is built from the uv-managed 3.11
interpreter. The project is installed in editable mode so its declared
dependencies (FastAPI, ARQ, SQLAlchemy, asyncpg, redis, pgvector, alembic)
come from pyproject.toml rather than a hand-maintained list.

Run with: python3 scripts/setup_env.py
"""
import pathlib
import subprocess
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_DIR = PROJECT_ROOT / ".venv"
PY311 = "/home/ubuntu/.local/bin/python3.11"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def main() -> int:
    print("=== Velox-AI environment setup ===\n")

    if not VENV_DIR.exists():
        VENV_DIR.parent.mkdir(parents=True, exist_ok=True)

    if not (VENV_DIR / "bin" / "python").exists():
        print(f"[1/3] Creating virtualenv at {VENV_DIR}")
        r = run([PY311, "-m", "venv", str(VENV_DIR)])
        if r.returncode != 0:
            print("      FAILED:", (r.stderr or r.stdout).strip()[:500])
            return 1
    else:
        print(f"[1/3] Virtualenv already exists at {VENV_DIR}")

    venv_py = VENV_DIR / "bin" / "python"

    print("\n[2/3] Ensuring pip inside venv")
    r = run([str(venv_py), "-m", "pip", "--version"])
    if r.returncode != 0:
        print("      pip missing — bootstrapping with ensurepip")
        r = run([str(venv_py), "-m", "ensurepip", "--upgrade"])
        if r.returncode != 0:
            print("      FAILED:", (r.stderr or r.stdout).strip()[:500])
            return 1
    print("     ", (r.stdout or r.stderr).strip().splitlines()[0])

    print("\n[3/3] Installing project (editable) + dependencies")
    r = run(
        [str(venv_py), "-m", "pip", "install", "-e", str(PROJECT_ROOT)],
        timeout=900,
        cwd=str(PROJECT_ROOT),
    )
    for line in (r.stdout or r.stderr).strip().splitlines()[-8:]:
        print("     ", line)
    if r.returncode != 0:
        print("      FAILED with exit code", r.returncode)
        return 1

    print(f"\n=== Setup complete. Use: {venv_py} ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
