from __future__ import annotations

import re
from pathlib import Path

from storylens.config import Repo
from storylens.report import Finding, error

CHECK = "secrets"
ALLOW_MARKER = "storylens: allow-secret"
PLACEHOLDERS = {
    "changeme", "password", "example", "redacted", "none", "null", "secret", "token", "your-password",
    "yourpassword", "<password>", "xxxx", "xxxxxx", "********",
}

PATTERNS = [
    ("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}\b")),
    ("Databricks token", re.compile(r"\bdapi[0-9a-f]{32}(?:-\d+)?\b")),
    ("Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    ("Azure storage key", re.compile(r"AccountKey=[A-Za-z0-9+/=]{40,}")),
    ("password in a connection string",
     re.compile(r"(?i)\b(?:pwd|password)\s*=\s*(?P<v>[^;'\"\s{}<>()\[\],]{3,})\s*(?:;|['\"]|$)", re.M)),
    ("hard-coded credential",
     re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|"
                r"client[_-]?secret|token)\b\s*[:=]\s*(?P<q>['\"])(?P<v>[^'\"\s]{4,})(?P=q)")),
]


def _is_placeholder(value: str) -> bool:
    v = value.strip().lower()
    return (v in PLACEHOLDERS or v.startswith(("<", "%", "$")) or "{" in v or "(" in v
            or set(v) <= set("*x.-_") or v.startswith(("your", "example", "dummy", "fake")))


def scan_text(text: str) -> list[tuple[int, str]]:
    """(line, kind) for each likely secret in text."""
    hits = []
    for name, pattern in PATTERNS:
        for m in pattern.finditer(text):
            if "v" in pattern.groupindex and _is_placeholder(m.group("v")):
                continue
            line_no = text.count("\n", 0, m.start()) + 1
            line = text.splitlines()[line_no - 1] if text else ""
            if ALLOW_MARKER in line:
                continue
            hits.append((line_no, name))
    return hits


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings = []
    for path in files:
        rel = repo.rel(path)
        if path.name == ".env" or (path.name.startswith(".env.") and not path.name.endswith(".example")):
            findings.append(error(CHECK, rel, "plaintext .env files must not be committed; "
                                              "StoryLens never stores credentials; people sign in with their usual method"))
            continue
        text = texts.get(path)
        if text is None:
            continue
        for line, kind in scan_text(text):
            findings.append(error(CHECK, rel, f"possible {kind}; remove it and rotate the credential "
                                              f"(or add `{ALLOW_MARKER}` if it is a fake example)", line))
    return findings
