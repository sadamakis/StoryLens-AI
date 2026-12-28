from __future__ import annotations

from pathlib import Path

from storylens.agents import build, contract_problems, discover
from storylens.config import Repo
from storylens.report import Finding, error, warning

CHECK = "agents"


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    agents, problems = discover(repo)
    findings = [error(CHECK, p.split(":", 1)[0], p.split(":", 1)[1].strip()) for p in problems]
    seen = set()
    for agent in agents:
        rel = repo.rel(agent.source)
        for level, message in contract_problems(repo, agent):
            if agent.template and "does not exist" in message:
                message = f"{message} (for the {agent.domain['name']} domain)"
            if (rel, level, message) in seen:  # a per-domain definition reports its own problems once
                continue
            seen.add((rel, level, message))
            findings.append((error if level == "error" else warning)(CHECK, rel, message))

    result = build(repo, check=True)
    for path in result.written:
        findings.append(error(CHECK, path.as_posix(), "generated agent file is missing or out of date; run `storylens build`"))
    for path in result.removed:
        findings.append(error(CHECK, path.as_posix(), "generated agent file has no source agent; run `storylens build`"))
    return findings
