from __future__ import annotations

import re
from pathlib import Path

from storylens.checks._markdown import parse_date
from storylens.config import Repo
from storylens.report import Finding, error

CHECK = "feedback-inbox"
FILENAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*\.md$")
STATUSES = ("new", "triaging", "fix in progress", "resolved", "won't fix", "wont fix")
REQUIRED = [
    ("title heading (`# ...`)", r"^#\s+\S"),
    ("**Logged by:**", r"\*\*Logged by:\*\*\s*\S"),
    ("**Date:**", r"\*\*Date:\*\*"),
    ("**Status:**", r"\*\*Status:\*\*"),
    ("`## What … got wrong` section", r"^##\s+What .+ got wrong"),
    ("`## Correct answer` section", r"^##\s+Correct answer"),
    ("`## Suggested fix location` section", r"^##\s+Suggested fix location"),
    ("`## Confidence` section", r"^##\s+Confidence"),
]


def applies(repo: Repo, path: Path) -> bool:
    parts = Path(repo.rel(path)).parts
    return parts[:3] == ("knowledge", "feedback", "inbox") and len(parts) == 4 \
        and path.suffix.lower() == ".md" and path.name.lower() != "readme.md"


def check_file(repo: Repo, path: Path, text: str) -> list[Finding]:
    rel, findings = repo.rel(path), []
    if not FILENAME.match(path.name):
        findings.append(error(CHECK, rel, "file name must be `YYYY-MM-DD-<name>-<short-slug>.md` (lowercase)"))
    for label, pattern in REQUIRED:
        if not re.search(pattern, text, re.M | re.I):
            findings.append(error(CHECK, rel, f"missing {label}"))
    m = re.search(r"\*\*Date:\*\*(.*)$", text, re.M)
    if m and parse_date(m.group(1)) is None:
        findings.append(error(CHECK, rel, "**Date:** must be YYYY-MM-DD"))
    m = re.search(r"\*\*Status:\*\*(.*)$", text, re.M)
    if m and not any(s in m.group(1).lower() for s in STATUSES):
        findings.append(error(CHECK, rel, "**Status:** must be New, Triaging, Fix in progress, Resolved or Won't fix"))
    return findings


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings = []
    for path in files:
        if applies(repo, path) and path in texts:
            findings.extend(check_file(repo, path, texts[path]))
    return findings
