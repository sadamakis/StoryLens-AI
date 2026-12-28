from __future__ import annotations

from pathlib import Path

from storylens.checks import (agents_check, blocked_terms, canonical, config_check, dictionary, feedback, large_files,
                              links, notebook, placeholders, secrets)
from storylens.config import Repo
from storylens.files import read_text, repo_files
from storylens.report import Finding

CHECKS = {
    "config": config_check.run,
    "agents": agents_check.run,
    "data-dictionary": dictionary.run,
    "canonical-query": canonical.run,
    "notebook": notebook.run,
    "feedback-inbox": feedback.run,
    "secrets": secrets.run,
    "links": links.run,
    "large-files": large_files.run,
    "blocked-terms": blocked_terms.run,
}
# Run only when named in --only (for example during setup), never by default or in CI.
OPTIONAL_CHECKS = {
    "placeholders": placeholders.run,
}


def validate(repo: Repo, include_dev: bool = False, only: list[str] | None = None) -> tuple[list[Finding], int]:
    files = repo_files(repo.root, include_dev=include_dev)
    texts: dict[Path, str] = {}
    for f in files:
        text = read_text(f)
        if text is not None:
            texts[f] = text
    findings: list[Finding] = []
    for name, run in {**CHECKS, **OPTIONAL_CHECKS}.items():
        if (only and name not in only) or (not only and name in OPTIONAL_CHECKS):
            continue
        findings.extend(run(repo, files, texts))
    return findings, len(files)
