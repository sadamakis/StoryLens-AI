"""Opt-in check: template placeholders (`<…>`) still left in the team's knowledge files.

Not run by default (a new team repo is full of them, and CI runs `validate --strict`). Run it with
`storylens validate --only placeholders` to see what setup still has to fill in.
"""
from __future__ import annotations

import re
from pathlib import Path

from storylens.config import Repo
from storylens.report import Finding, warning

CHECK = "placeholders"
PLACEHOLDER = re.compile(r"(?<![\w`(])<(?![/!])(?!https?:)(?!br\b)[A-Za-z][^<>\n]{0,150}>")
CODE_FENCE = re.compile(r"^```.*?^```", re.M | re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
COMMENT = re.compile(r"<!--.*?-->", re.S)
TEAM_DIRS = {"knowledge", "data-dictionaries", "canonical-queries"}


def applies(repo: Repo, path: Path) -> bool:
    parts = Path(repo.rel(path)).parts
    if path.suffix.lower() != ".md" or not parts:
        return False
    if parts == ("OWNERS.md",):
        return True
    return parts[0] in TEAM_DIRS and "feedback" not in parts


def _blank(match: re.Match) -> str:
    # Keep line numbers: replace the matched text with its newlines only.
    return "\n" * match.group(0).count("\n")


def placeholders(text: str) -> list[tuple[int, str]]:
    cleaned = INLINE_CODE.sub("", COMMENT.sub(_blank, CODE_FENCE.sub(_blank, text)))
    found = []
    for number, line in enumerate(cleaned.splitlines(), start=1):
        found.extend((number, m.group(0)) for m in PLACEHOLDER.finditer(line))
    return found


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings = []
    for path in files:
        if not (applies(repo, path) and path in texts):
            continue
        found = placeholders(texts[path])
        if found:
            line, text = found[0]
            more = f" (and {len(found) - 1} more)" if len(found) > 1 else ""
            findings.append(warning(CHECK, repo.rel(path), f"template placeholder to fill: {text}{more}", line))
    return findings
