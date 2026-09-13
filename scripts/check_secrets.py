"""Scan staged changes for secrets before they enter git history.

A secret that reaches a commit is not removed by deleting the file: it stays in
the object store, in every clone, and in every fork. This runs as a pre-commit
hook so the check happens before that point rather than after.

Only *added* lines are scanned, which keeps it fast and keeps it from failing on
secrets that are already committed (fixing those is a rotation job, not a hook's).

    python3 scripts/check_secrets.py          # scan staged changes
    python3 scripts/check_secrets.py --all    # scan every tracked file
"""

import re
import subprocess
import sys

# Patterns that are a secret on their own, regardless of context. Each is
# anchored on a prefix that a provider actually issues, so false positives are
# rare enough that the hook stays trustworthy.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI/Anthropic key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("OpenRouter key", re.compile(r"\bsk-or-v1-[A-Za-z0-9]{32,}")),
    ("NVIDIA key", re.compile(r"\bnvapi-[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

# Assignment of a long literal to a secret-shaped name. Deliberately requires
# quotes and a 16+ character value so `api_key = settings.api_key` passes.
ASSIGNMENT = re.compile(
    r"""(?ix)
    \b(api[_-]?key|auth[_-]?token|access[_-]?token|secret[_-]?key|client[_-]?secret|password)\b
    \s*[:=]\s*
    ["'][^"'\s]{16,}["']
    """
)

# Values that are obviously placeholders. Matched case-insensitively against the
# whole line, since a placeholder makes the rest of the line safe too.
PLACEHOLDERS = re.compile(
    r"(?i)your[-_]?(key|token|secret)|placeholder|changeme|change-this|"
    r"example\.com|xxx+|\byour\b|dummy|fake|redacted|<[a-z_-]+>|\.\.\."
)


def _staged_added_lines() -> list[tuple[str, int, str]]:
    """Return (path, line number, text) for every line staged for addition."""
    diff = subprocess.run(
        ["git", "diff", "--cached", "--unified=0", "--diff-filter=ACM", "--no-color"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    found: list[tuple[str, int, str]] = []
    path = ""
    lineno = 0
    for raw in diff.splitlines():
        if raw.startswith("+++ b/"):
            path = raw[6:]
        elif raw.startswith("@@"):
            # @@ -a,b +c,d @@ — the post-image start is what we report.
            match = re.search(r"\+(\d+)", raw)
            lineno = int(match.group(1)) if match else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            found.append((path, lineno, raw[1:]))
            lineno += 1
    return found


def _tracked_lines() -> list[tuple[str, int, str]]:
    """Return (path, line number, text) for every line of every tracked file."""
    paths = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True
    ).stdout.split()
    found: list[tuple[str, int, str]] = []
    for path in paths:
        try:
            with open(path, encoding="utf-8", errors="ignore") as handle:
                for number, text in enumerate(handle, start=1):
                    found.append((path, number, text.rstrip("\n")))
        except OSError:
            continue
    return found


def scan(lines: list[tuple[str, int, str]]) -> list[str]:
    """Return a human-readable finding for each line that looks like a secret."""
    findings: list[str] = []
    for path, number, text in lines:
        if PLACEHOLDERS.search(text):
            continue
        for label, pattern in PATTERNS:
            if pattern.search(text):
                findings.append(f"{path}:{number}: {label}")
                break
        else:
            if ASSIGNMENT.search(text):
                findings.append(f"{path}:{number}: hardcoded credential")
    return findings


def main() -> int:
    """Check the requested scope and report."""
    check_all = "--all" in sys.argv
    lines = _tracked_lines() if check_all else _staged_added_lines()
    scope = "tracked files" if check_all else "staged changes"

    findings = scan(lines)
    if not findings:
        print(f"secret scan: clean ({len(lines)} lines, {scope})")
        return 0

    print(f"secret scan: {len(findings)} finding(s) in {scope}\n", file=sys.stderr)
    for finding in findings:
        print(f"  {finding}", file=sys.stderr)
    print(
        "\nIf these are real, move them into .env (gitignored) and rotate them at\n"
        "the provider — a value that was committed must be treated as leaked even\n"
        "if the commit is later removed.\n"
        "If a line is a false positive, make the placeholder obvious (e.g. the\n"
        "value contains 'your-key-here') or add it to PLACEHOLDERS.\n"
        "To bypass once: git commit --no-verify",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
