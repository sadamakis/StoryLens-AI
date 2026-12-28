from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from storylens.checks._markdown import line_of, parse_date
from storylens.config import Repo
from storylens.report import Finding, error, warning

CHECK = "data-dictionary"
SKIP_NAMES = {"index.md", "readme.md", "changelog.md"}

REQUIRED = [
    ("`## Table:` heading", r"^##\s+Table:\s*\S"),
    ("**Purpose:**", r"\*\*Purpose:\*\*\s*\S"),
    ("**Grain:**", r"\*\*Grain:\*\*\s*\S"),
    ("**Table type:**", r"\*\*Table type:\*\*\s*\S"),
    ("column table with `Column` and `Type` headers", r"^\|\s*Column\s*\|\s*Type\s*\|"),
    ("**Join keys:**", r"\*\*Join keys?:\*\*\s*\S"),
    ("**Last validated:**", r"\*\*Last validated:\*\*"),
]
RECOMMENDED = [
    ("**Common filters:**", r"\*\*Common filters:\*\*"),
    ("**Gotchas:**", r"\*\*Gotchas[^*]*:\*\*"),
    ("an example ```sql block", r"```sql"),
]


def applies(repo: Repo, path: Path) -> bool:
    parts = Path(repo.rel(path)).parts
    return len(parts) > 1 and parts[0] == "data-dictionaries" and path.suffix.lower() == ".md" \
        and path.name.lower() not in SKIP_NAMES


def check_file(repo: Repo, path: Path, text: str, today: date | None = None) -> list[Finding]:
    rel, findings = repo.rel(path), []
    for label, pattern in REQUIRED:
        if not re.search(pattern, text, re.M | re.I):
            findings.append(error(CHECK, rel, f"missing {label}"))
    for label, pattern in RECOMMENDED:
        if not re.search(pattern, text, re.M | re.I):
            findings.append(warning(CHECK, rel, f"recommended: add {label}"))

    m = re.search(r"\*\*Last validated:\*\*(.*)$", text, re.M | re.I)
    if m:
        line = line_of(text, r"\*\*Last validated:\*\*")
        validated = parse_date(m.group(1))
        today = today or date.today()
        if validated is None:
            findings.append(warning(CHECK, rel, "not yet validated against the source (no date on **Last validated:**)", line))
        elif validated > today:
            findings.append(warning(CHECK, rel, f"**Last validated:** {validated} is in the future", line))
        elif (today - validated).days > repo.staleness_days:
            findings.append(warning(CHECK, rel, f"stale: last validated {validated} "
                                                f"(more than {repo.staleness_days} days ago)", line))
    return findings


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings = []
    for path in files:
        if applies(repo, path) and path in texts:
            findings.extend(check_file(repo, path, texts[path]))
    return findings
