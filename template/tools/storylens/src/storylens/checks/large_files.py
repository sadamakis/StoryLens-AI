from __future__ import annotations

import re
from pathlib import Path

from storylens.config import Repo
from storylens.report import Finding, warning

CHECK = "large-files"
ROOTS = {"knowledge", "data-dictionaries", "canonical-queries", "agents", "overrides", ".storylens"}
DEFAULT_LIMIT = 15_000
CONTENTS = re.compile(r"^##\s+(Contents|Sections|Index|Table of contents)\b", re.M | re.I)


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    """AI tools often read files in limited chunks; big files need a contents list to be read by section."""
    try:
        limit = int((repo.config.get("validation") or {}).get("large_file_bytes") or DEFAULT_LIMIT)
    except (TypeError, ValueError):
        limit = DEFAULT_LIMIT
    findings = []
    for path in files:
        parts = Path(repo.rel(path)).parts
        if path.suffix.lower() != ".md" or not parts or parts[0] not in ROOTS or path not in texts:
            continue
        size = len(texts[path].encode("utf-8"))
        head = "\n".join(texts[path].splitlines()[:60])
        if size > limit and not CONTENTS.search(head):
            findings.append(warning(CHECK, repo.rel(path), f"{size:,} bytes with no `## Contents` near the top; add a "
                                                           "contents list so assistants can read it by section, or split it"))
    return findings
