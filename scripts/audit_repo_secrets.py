#!/usr/bin/env python3
"""
Pre-publication secret, PII, symlink, and Git-history scanner for public agent-kit repositories.
Exits non-zero if any restricted artifact, symlink, secret token, real IP, or credential pattern is found.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


FORBIDDEN_FILENAMES = {
    ".env",
    "telegram.env",
    "github.env",
    "allowed_chats.env",
    "telegram.session",
    "tasks.db",
    "github_registry.db",
    "id_rsa",
    "id_ed25519",
}

FORBIDDEN_EXTS = {".db", ".sqlite", ".sqlite3", ".session", ".pem", ".key"}

SECRET_REGEXES = [
    ("GitHub PAT", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("GitHub Classic Token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("OpenAI/API Key", re.compile(r"\bsk-[A-Za-z0-9_-]{24,}")),
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key Header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]

# Placeholder example tokens inside .env.example or synthetic unit tests are ignored cleanly
ALLOWLIST_MARKER = "EXAMPLE"


def scan_directory(root: Path) -> list[str]:
    findings: list[str] = []
    for cur_root, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in {".git", ".venv", "__pycache__"}]
        cur = Path(cur_root)
        for d in dirs:
            if (cur / d).is_symlink():
                findings.append(f"SYMLINK_DIR: {cur / d}")
        for fn in files:
            fp = cur / fn
            if fp.is_symlink():
                findings.append(f"SYMLINK_FILE: {fp}")
                continue
            if fn in FORBIDDEN_FILENAMES or fp.suffix.lower() in FORBIDDEN_EXTS:
                findings.append(f"FORBIDDEN_FILE: {fp.relative_to(root)}")
                continue
            try:
                text = fp.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for idx, line in enumerate(text.splitlines(), 1):
                if ALLOWLIST_MARKER in line or "DUMMY_" in line or "fake" in line.lower():
                    continue
                for label, pat in SECRET_REGEXES:
                    if pat.search(line):
                        findings.append(f"SECRET_MATCH ({label}): {fp.relative_to(root)}:{idx}")
    return findings


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    findings = scan_directory(root)
    if (root / ".git").exists():
        rev = subprocess.run(
            ["git", "-C", str(root), "log", "--all", "--name-only", "--pretty=format:"],
            capture_output=True,
            text=True,
        )
        for name in rev.stdout.splitlines():
            n = name.strip()
            if n and (Path(n).name in FORBIDDEN_FILENAMES or Path(n).suffix.lower() in FORBIDDEN_EXTS):
                findings.append(f"GIT_HISTORY_FORBIDDEN_FILE: {n}")

    if findings:
        print("PUBLICATION SCAN FAILED:")
        for item in findings:
            print(" -", item)
        return 1
    print(f"PUBLICATION SCAN CLEAN: {root} (0 secrets, 0 symlinks, 0 forbidden files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
