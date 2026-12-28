from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from itertools import combinations
from pathlib import Path

from storylens.checks._markdown import is_placeholder, line_of, parse_date, parse_table, section
from storylens.config import Repo
from storylens.report import Finding, error, warning

CHECK = "canonical-query"
CONFLICT_CHECK = "golden-metrics"
SKIP_NAMES = {"index.md", "readme.md", "changelog.md"}


@dataclass(frozen=True)
class GoldenRow:
    path: str
    metric: str
    segment: str
    period: str
    value: str
    tier: str
    rank: int
    as_of: str

    @property
    def key(self) -> tuple[str, str, str]:
        return tuple(re.sub(r"\s+", " ", v.strip().lower()) for v in (self.metric, self.segment, self.period))


def applies(repo: Repo, path: Path) -> bool:
    parts = Path(repo.rel(path)).parts
    return len(parts) > 1 and parts[0] == "canonical-queries" and path.suffix.lower() == ".md" \
        and path.name.lower() not in SKIP_NAMES and "templates" not in parts


def _column(row: dict[str, str], *names: str) -> str:
    for name in names:
        for header, value in row.items():
            if header.startswith(name):
                return value
    return ""


def tier_rank(repo: Repo, cell: str) -> int | None:
    """0 = highest configured tier; len(tiers) = Missing; None = not a tier."""
    lowered = cell.lower()
    for i, tier in enumerate(repo.tiers):
        if re.search(rf"(?<![a-z0-9]){re.escape(tier.lower())}(?![a-z0-9])", lowered):
            return i
    if repo.missing_label.lower() in lowered:
        return len(repo.tiers)
    return None


def golden_rows(repo: Repo, path: Path, text: str) -> list[GoldenRow]:
    block = section(text, "Golden metrics")
    if block is None:
        return []
    rows = []
    for row in parse_table(block):
        metric = _column(row, "metric")
        tier_cell = _column(row, "tier")
        rank = tier_rank(repo, tier_cell)
        if is_placeholder(metric) or rank is None:
            continue
        rows.append(GoldenRow(
            path=repo.rel(path), metric=metric, segment=_column(row, "segment"), period=_column(row, "period"),
            value=_column(row, "golden value", "value"), tier=tier_cell, rank=rank,
            as_of=_column(row, "data as of", "as of"),
        ))
    return rows


def check_file(repo: Repo, path: Path, text: str, today: date | None = None) -> list[Finding]:
    rel, findings = repo.rel(path), []
    if not re.search(r"^>\s*\*\*Status:\*\*.*\*\*Golden tier:\*\*", text, re.M):
        findings.append(error(CHECK, rel, "missing status line: `> **Status:** … **Golden tier:** …`"))
    if not re.search(r"^##\s+Cheat sheet", text, re.M | re.I):
        findings.append(error(CHECK, rel, "missing `## Cheat sheet` section"))

    rows = golden_rows(repo, path, text)
    if section(text, "Golden metrics") is None:
        findings.append(error(CHECK, rel, "missing `## Golden metrics` section"))
    elif not rows:
        tiers = ", ".join(repo.tiers)
        findings.append(error(CHECK, rel, f"golden metrics need at least one row with a tier ({tiers}) "
                                          f"or `{repo.missing_label}` with an owner"))
    elif all(r.rank == len(repo.tiers) for r in rows):
        owner = re.search(r"\*\*Owner:\*\*\s*([^|\n]+)", text)
        if not owner or is_placeholder(owner.group(1)):
            findings.append(error(CHECK, rel, f"golden metrics are `{repo.missing_label}`: name an owner in **Owner:**",
                                  line_of(text, r"^##\s+Golden metrics")))

    ref = section(text, "Reference implementation")
    if ref is None:
        findings.append(error(CHECK, rel, "missing `## Reference implementation` section"))
    elif not (re.search(r"\.sql>?\)", ref) or "```sql" in text):
        findings.append(error(CHECK, rel, "reference implementation must link a `.sql` file or include a ```sql block"))
    elif not re.search(r"\]\(<?https?://", ref):
        findings.append(warning(CHECK, rel, "recommended: link the published deliverable under Reference implementation"))

    m = re.search(r"\*\*Last tied out:\*\*\s*([^|\n]*)", text)
    tied = parse_date(m.group(1)) if m else None
    if tied is None:
        findings.append(warning(CHECK, rel, "no **Last tied out:** date"))
    elif ((today or date.today()) - tied).days > repo.staleness_days:
        findings.append(warning(CHECK, rel, f"stale: last tied out {tied} (more than {repo.staleness_days} days ago)"))
    return findings


def _norm(value: str) -> str:
    return re.sub(r"\s+", "", value).lower()


def conflicts(repo: Repo, rows: list[GoldenRow]) -> list[Finding]:
    findings, groups = [], {}
    for row in rows:
        if row.rank < len(repo.tiers) and not is_placeholder(row.value):
            groups.setdefault(row.key, []).append(row)
    for key, members in groups.items():
        label = " / ".join(k for k in key if k)
        for a, b in combinations(members, 2):
            if _norm(a.value) == _norm(b.value):
                continue
            hi, lo = sorted((a, b), key=lambda r: r.rank)
            detail = (f"`{label}`: {hi.value} ({hi.tier.strip()}, as of {hi.as_of or '?'}, {hi.path}) vs "
                      f"{lo.value} ({lo.tier.strip()}, as of {lo.as_of or '?'}, {lo.path})")
            if _norm(a.as_of) == _norm(b.as_of):
                rule = " — the higher tier wins; a lower tier never overrides it" if hi.rank != lo.rank else ""
                findings.append(error(CONFLICT_CHECK, hi.path, f"conflicting golden values for {detail}{rule}"))
            else:
                findings.append(warning(CONFLICT_CHECK, hi.path, f"possible restatement for {detail}; keep both and note the newer"))
    return findings


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings, rows = [], []
    for path in files:
        if applies(repo, path) and path in texts:
            findings.extend(check_file(repo, path, texts[path]))
            rows.extend(golden_rows(repo, path, texts[path]))
    return findings + conflicts(repo, rows)
