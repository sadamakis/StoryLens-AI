from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

from storylens.checks._markdown import without_code
from storylens.config import Repo
from storylens.report import Finding, error, warning

CHECK = "links"
LINK = re.compile(r"\[[^\]]*\]\((<[^>]*>|[^)\s]+)(?:\s+\"[^\"]*\")?\)")
EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#|//)", re.I)


def check_file(repo: Repo, path: Path, text: str) -> list[Finding]:
    rel, findings = repo.rel(path), []
    for line_no, line in enumerate(without_code(text).splitlines(), start=1):
        for m in LINK.finditer(line):
            raw = m.group(1)
            target = raw[1:-1] if raw.startswith("<") and raw.endswith(">") else raw
            if not target or EXTERNAL.match(target) or "{{" in target:
                continue
            if raw.startswith("<") and "/" not in target and "." not in target:
                findings.append(warning(CHECK, rel, f"placeholder link `{raw}` — replace it with a real target", line_no))
                continue
            file_part = unquote(target.split("#", 1)[0].split("?", 1)[0])
            if not file_part:
                continue
            resolved = (repo.root / file_part.lstrip("/")) if file_part.startswith("/") else (path.parent / file_part)
            if not resolved.exists():
                findings.append(error(CHECK, rel, f"broken link to `{target}`", line_no))
    return findings


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings = []
    for path in files:
        parts = Path(repo.rel(path)).parts
        if path.suffix.lower() != ".md" or parts[:2] == (".storylens", "templates") or path not in texts:
            continue
        findings.extend(check_file(repo, path, texts[path]))
    return findings
