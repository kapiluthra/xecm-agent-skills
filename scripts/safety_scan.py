"""
Safety scan: fail if any file in the repo contains likely client data.

Checks for:
- Real IP addresses (non-example RFC 5737 / documentation ranges)
- Real domain names (not *.example.com or *.example.org)
- Common credential patterns (passwords, API keys, tokens in assignment form)
- Client-specific identifiers (patterns that look like internal project names)

Run before every PR:
    python scripts/safety_scan.py

Exit 0 = clean. Exit 1 = violations found.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent

# Files and directories to skip
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules"}
SKIP_FILES = {"safety_scan.py"}  # don't scan ourselves

# Patterns that indicate potential client / credential data
PATTERNS = {
    "real_ip": re.compile(
        r"\b(?!10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|127\.|0\.0\.0\.|"
        r"(?:192|198)\.51\.100\.|203\.0\.113\.|100\.6[4-9]\.|100\.[7-9]\d\.|100\.1[01]\d\.|100\.12[0-7]\.)"
        r"(\d{1,3}\.){3}\d{1,3}\b"
    ),
    "real_hostname": re.compile(
        r"\b(?!otcs\.example\.com|your-otcs-host|otcs-host|localhost|example\.com|example\.org)"
        r"[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\."
        r"(internal|corp|local|net|io|com|org|co)\b",
        re.IGNORECASE,
    ),
    "credential_assignment": re.compile(
        r'(password|passwd|secret|api_key|apikey|token|credential)\s*[=:]\s*["\'](?!<)[^"\']{6,}["\']',
        re.IGNORECASE,
    ),
    "aws_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key_header": re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}

# False-positive allowlist — lines containing these strings are skipped
ALLOWLIST_SUBSTRINGS = [
    "example.com",
    "example.org",
    "otcs.example",
    "your-otcs-host",
    "<OTCSTicket>",
    "<your-password>",
    "your-password",
    "<password>",
    "changeit",          # standard Java keystore placeholder
    "svc-account",
    "alice",
    "bob",
    "acme",
    "# ",                # comment lines
    "//",
]


def should_scan(path: Path) -> bool:
    for part in path.parts:
        if part in SKIP_DIRS:
            return False
    if path.name in SKIP_FILES:
        return False
    suffix = path.suffix.lower()
    return suffix in {".md", ".py", ".json", ".http", ".yaml", ".yml", ".txt", ".sh", ".ps1"}


def scan_file(path: Path) -> list[tuple[int, str, str]]:
    violations = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return violations

    for lineno, line in enumerate(lines, start=1):
        # Skip lines that contain allowlisted substrings
        if any(allow in line for allow in ALLOWLIST_SUBSTRINGS):
            continue

        for pattern_name, pattern in PATTERNS.items():
            if pattern.search(line):
                violations.append((lineno, pattern_name, line.strip()[:120]))

    return violations


def main() -> int:
    all_violations: list[tuple[Path, int, str, str]] = []

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if not should_scan(path):
            continue

        file_violations = scan_file(path)
        for lineno, pattern_name, snippet in file_violations:
            all_violations.append((path.relative_to(ROOT), lineno, pattern_name, snippet))

    if all_violations:
        print(f"SAFETY SCAN FAILED — {len(all_violations)} violation(s) found:\n")
        for file_path, lineno, pattern_name, snippet in all_violations:
            print(f"  {file_path}:{lineno} [{pattern_name}]")
            print(f"    {snippet}\n")
        return 1

    print(f"Safety scan passed — {sum(1 for p in ROOT.rglob('*') if p.is_file() and should_scan(p))} files checked, 0 violations.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
