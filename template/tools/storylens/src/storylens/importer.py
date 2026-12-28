"""`storylens import`: bring existing documentation into StoryLens format, marked Draft for review.

- dictionary: split a markdown file that documents many tables into one file per table.
- canonical: copy canonical-query files (and the .sql files they link) into a domain, fixing what the
  validator needs (status line, cheat sheet, a golden-metrics row: `Missing` when nothing is published).
- knowledge: append a section of an existing document to a domain's rules, gotchas, metrics or stakeholders.

Nothing is invented: what the source doesn't say is written as "to confirm". Relative links to files that
weren't imported become plain text, so link checks stay clean.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from storylens.config import Repo

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$", re.M)
IDENT = r"(?:\[[^\]]+\]|[A-Za-z_][\w$]*)"
NAME = re.compile(rf"{IDENT}(?:\.{IDENT}){{0,3}}")
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\((<[^>]+>|[^)\s]+)\)")
KNOWLEDGE_FILES = {"rules": "business-rules.md", "gotchas": "gotchas.md", "metrics": "metrics.md",
                   "stakeholders": "stakeholders.md"}


@dataclass
class Report:
    created: list[str] = field(default_factory=list)
    merged: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def lines(self, dry_run: bool) -> list[str]:
        verb = "Would create" if dry_run else "Created"
        out = [f"{verb} {len(self.created)}, merged into {len(self.merged)}, skipped {len(self.skipped)}."]
        out += [f"  + {p}" for p in self.created] + [f"  ~ {p}" for p in self.merged]
        out += [f"  - {p}" for p in self.skipped] + [f"  ! {n}" for n in self.notes]
        return out


# ── Markdown helpers ────────────────────────────────────────────────────────────────────────────────
def sections(text: str, level: int) -> list[tuple[str, str]]:
    """(title, body) for each heading of exactly `level`; the body runs to the next heading at that level or higher."""
    heads = [m for m in HEADING.finditer(text) if len(m.group(1)) <= level]
    out = []
    for i, m in enumerate(heads):
        if len(m.group(1)) != level:
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        out.append((m.group(2).strip(), text[m.end():end].strip("\n")))
    return out


def find_section(text: str, wanted: str) -> tuple[int, str, str] | None:
    """The first heading containing `wanted` (any level): (level, title, body up to the next same-or-higher heading)."""
    heads = list(HEADING.finditer(text))
    for i, m in enumerate(heads):
        if wanted.lower() in m.group(2).lower():
            level = len(m.group(1))
            end = next((h.start() for h in heads[i + 1:] if len(h.group(1)) <= level), len(text))
            return level, m.group(2).strip(), text[m.end():end].strip("\n")
    return None


def tables(body: str) -> list[tuple[list[str], list[list[str]], str]]:
    """Markdown tables: (header cells, rows, raw text)."""
    out, block = [], []
    for line in body.splitlines() + [""]:
        if line.lstrip().startswith("|"):
            block.append(line)
            continue
        if len(block) >= 2 and re.match(r"^\s*\|?\s*:?-{2,}", block[1]):
            cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in block]
            out.append((cells[0], [r for r in cells[2:] if any(r)], "\n".join(block)))
        block = []
    return out


def _clean(value: str) -> str:
    return re.sub(r"\*\*|`", "", value).strip()


def demote(text: str, minimum: int) -> str:
    """Shift headings down so the shallowest one is at `minimum`."""
    levels = [len(m.group(1)) for m in HEADING.finditer(text)]
    if not levels or min(levels) >= minimum:
        return text
    shift = minimum - min(levels)
    return HEADING.sub(lambda m: "#" * min(len(m.group(1)) + shift, 6) + " " + m.group(2), text)


def neutralize_links(path: Path) -> int:
    """Turn relative links to missing files into plain text. Returns how many were changed."""
    text = path.read_text(encoding="utf-8")
    count = 0

    def fix(m: re.Match) -> str:
        nonlocal count
        target = m.group(2).strip("<>")
        if re.match(r"^(https?:|mailto:|#)", target):
            return m.group(0)
        file_part = target.split("#", 1)[0]
        if not file_part or (path.parent / file_part).exists():
            return m.group(0)
        count += 1
        return f"[{m.group(1)}] (not imported: `{file_part}`)"

    new = LINK.sub(fix, text)
    if count:
        path.write_text(new, encoding="utf-8")
    return count


# ── Data dictionaries ───────────────────────────────────────────────────────────────────────────────
def _split_name(raw: str) -> list[str]:
    return [p.strip("[]` ") for p in re.findall(IDENT, raw)]


def _overview(body: str) -> dict[str, str]:
    found = {}
    for header, rows, _ in tables(body):
        if len(header) >= 2 and header[0].lower() in ("field", "property", "attribute", "item"):
            for row in rows:
                if len(row) >= 2:
                    found[_clean(row[0]).lower()] = _clean(row[1])
    for m in re.finditer(r"^>?\s*\*\*([A-Za-z ]+):\*\*\s*(.+)$", body, re.M):
        found.setdefault(m.group(1).strip().lower(), _clean(m.group(2)))
    return found


def _column_table(body: str):
    for header, rows, raw in tables(body):
        if header and "column" in header[0].lower():
            return header, rows, raw
    return None


def _convert_columns(header: list[str], rows: list[list[str]]) -> tuple[list[str], list[str]]:
    lower = [h.lower() for h in header]

    def pick(*words):
        return next((i for i, h in enumerate(lower) if any(w in h for w in words)), None)

    i_type, i_desc = pick("type"), pick("description", "meaning", "definition", "notes")
    lines = ["| Column | Type | Business meaning | Valid values / notes |",
             "|--------|------|------------------|----------------------|"]
    joins = []
    for row in rows:
        cells = row + [""] * (len(header) - len(row))
        others = [c for i, c in enumerate(cells) if i not in (0, i_type, i_desc) and c]
        desc = cells[i_desc] if i_desc is not None else ""
        lines.append(f"| {cells[0]} | {cells[i_type] if i_type is not None and cells[i_type] else 'to confirm'} "
                     f"| {desc or 'to confirm'} | {'; '.join(others)} |")
        m = re.search(r"[Jj]oin(?:s)?(?: key)? to `?([\w.\[\]]+)`?", desc)
        if m:
            joins.append(f"{cells[0].strip()} → `{m.group(1)}`")
    return lines, joins


def _gotchas(body: str) -> tuple[list[str], str]:
    for level in (3, 4):
        for title, text in sections(body, level):
            if "gotcha" in title.lower():
                bullets = [line for line in text.splitlines() if re.match(r"^\s*(?:[-*]|\d+\.)\s+", line)]
                return bullets, f"{'#' * level} {title}\n{text}"
    return [], ""


def import_dictionary(repo: Repo, source: Path, connection: str, database: str | None = None,
                      schema: str | None = None, level: int = 2, dry_run: bool = False) -> Report:
    report = Report()
    names = [str(c.get("name")) for c in repo.config.get("connections") or [] if isinstance(c, dict)]
    if connection not in names:
        raise ValueError(f"Unknown connection `{connection}`; add it to storylens.yaml first (known: {', '.join(names) or 'none'}).")
    text = source.read_text(encoding="utf-8-sig")
    written = []
    for title, body in sections(text, level):
        columns = _column_table(body)
        if columns is None:
            report.skipped.append(f"{title} (no column table)")
            continue
        info = _overview(body)
        name_source = info.get("full path") or re.sub(r"^\s*(?:\d+[.)]\s*)?(?:(?:table|view)\s*:\s*)?", "", title,
                                                       flags=re.I)
        match = NAME.search(name_source.replace("`", ""))
        if not match:
            report.skipped.append(f"{title} (no table name found)")
            continue
        parts = _split_name(match.group(0))
        table = parts[-1]
        schema_name = parts[-2] if len(parts) >= 2 else (schema or "dbo")
        db_name = parts[-3] if len(parts) >= 3 else (database or "default")
        server_note = (f"**Server:** `{parts[-4]}`, reached through a linked server from `{connection}` "
                       f"(name it in SQL as `{'.'.join(parts)}`)") if len(parts) >= 4 else ""
        rel = Path("data-dictionaries") / connection / db_name.lower() / schema_name.lower() / f"{table.lower()}.md"
        target = repo.root / rel
        col_lines, joins = _convert_columns(columns[0], columns[1])
        bullets, gotcha_block = _gotchas(body)
        example = re.search(r"```sql\n.*?```", body, re.S)
        notes = body.replace(columns[2], "").replace(gotcha_block, "")
        for header, _, raw in tables(notes):
            if len(header) >= 2 and header[0].lower() in ("field", "property", "attribute", "item"):
                notes = notes.replace(raw, "")  # its values are in the fields above
        notes = re.sub(r"^#{3,6}\s+(Overview|Columns)\s*$\n?", "", notes, flags=re.M | re.I)
        notes = demote(re.sub(r"\n{3,}", "\n\n", notes).strip(), 3)
        stamp = f"**Imported from:** `{source.name}` § {title} on {date.today().isoformat()} (review, then remove this line)"
        if target.exists():
            report.merged.append(rel.as_posix())
            if not dry_run:
                extra = (f"\n\n## Imported notes ({source.name} § {title})\n\n{stamp}\n\n"
                         + "\n".join(col_lines) + ("\n\n" + "\n".join(bullets) if bullets else "")
                         + (f"\n\n{notes}" if notes else "") + "\n")
                target.write_text(target.read_text(encoding="utf-8").rstrip("\n") + extra, encoding="utf-8")
                written.append(target)
            continue
        purpose = info.get("purpose") or "to confirm"
        grain = info.get("grain") or "to confirm"
        content = [
            f"## Table: {schema_name}.{table}", "",
            "**Status:** Draft",
            f"**Purpose:** {purpose}",
            f"**Grain:** {grain}",
            f"**Table type:** {info.get('table type') or info.get('type') or 'to confirm'}",
            *([server_note] if server_note else []), "",
            "**Key columns:**", "", *col_lines, "",
            f"**Join keys:** {'; '.join(joins) if joins else 'to confirm (see Imported notes)'}",
            f"**Common filters:** {info.get('common filters') or 'to confirm (see Imported notes)'}",
            "**Gotchas:**" + ("" if bullets else " to confirm"), *bullets, "",
        ]
        if example:
            content += ["**Example:**", "", example.group(0), ""]
            notes = notes.replace(example.group(0), "").strip()
        if notes:
            content += ["## Imported notes", "", notes, ""]
        content += [stamp, "", "**Last validated:** not yet (Draft)", ""]
        report.created.append(rel.as_posix())
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(content), encoding="utf-8")
            written.append(target)
            _index_row(repo.root / "data-dictionaries" / "index.md",
                       f"| {connection} | {db_name} | {schema_name} | [{table}]({rel.relative_to('data-dictionaries').as_posix()}) "
                       f"| {purpose if len(purpose) < 90 else purpose[:87] + '…'} |")
    _finish(written, report, repo)
    return report


def _index_row(index: Path, row: str) -> None:
    text = index.read_text(encoding="utf-8") if index.is_file() else ""
    if row.split("](")[1].split(")")[0] in text:
        return
    lines = [line for line in text.rstrip("\n").splitlines()
             if not re.fullmatch(r"\|(\s*<[^|]*>\s*\|)+", line.strip())]  # drop template placeholder rows
    index.write_text("\n".join(lines) + "\n" + row + "\n", encoding="utf-8")


def _finish(written: list[Path], report: Report, repo: Repo | None = None) -> None:
    changed = sum(neutralize_links(p) for p in written if p.suffix == ".md")
    if changed:
        report.notes.append(f"{changed} link(s) to files that weren't imported were turned into plain text")
    if repo is not None:
        restored = restore_links(repo)
        if restored:
            report.notes.append(f"{restored} link(s) from earlier imports now point to imported files again")


NOT_IMPORTED = re.compile(r"\[(?P<text>[^\]\n]+)\] \(not imported: `(?P<target>[^`]+)`\)")


def restore_links(repo: Repo) -> int:
    """Turn `[text] (not imported: `path`)` back into a link when the file now exists (imported later)."""
    count = 0
    for folder in ("data-dictionaries", "canonical-queries", "knowledge"):
        for path in (repo.root / folder).rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            if "(not imported: `" not in text:
                continue

            def fix(m: re.Match) -> str:
                nonlocal count
                if (path.parent / m.group("target")).exists():
                    count += 1
                    return f"[{m.group('text').strip()}]({m.group('target')})"
                return m.group(0)

            new = NOT_IMPORTED.sub(fix, text)
            if new != text:
                path.write_text(new, encoding="utf-8")
    return count


# ── Canonical queries ───────────────────────────────────────────────────────────────────────────────
def _patch_canonical(text: str, title: str, tiers: list[str], missing: str) -> tuple[str, list[str]]:
    fixes = []
    h1 = re.search(r"^#\s+.*$", text, re.M)
    if not h1:
        text = f"# {title}\n\n" + text
        h1 = re.search(r"^#\s+.*$", text, re.M)
        fixes.append("added a title")
    status = re.search(r"^>\s*\*\*Status:\*\*.*$", text, re.M)
    if not status or "**Golden tier:**" not in status.group(0):
        line = f"> **Status:** ⬜ Draft (imported) | **Owner:** to confirm | **Golden tier:** {missing} | **Last tied out:** not yet"
        if status:
            text = text.replace(status.group(0), status.group(0).rstrip() + f" | **Golden tier:** {missing}")
        else:
            text = text[:h1.end()] + "\n\n" + line + text[h1.end():]
        fixes.append("added the status line")
    status = re.search(r"^>\s*\*\*Status:\*\*.*$", text, re.M)
    if not re.search(r"^##\s+Cheat sheet", text, re.M | re.I):
        text = text[:status.end()] + "\n\n## Cheat sheet\n\nTo confirm: the source has no cheat sheet; see below.\n" \
            + text[status.end():]
        fixes.append("added a Cheat sheet section")
    golden = re.search(r"^##\s+Golden metrics.*$", text, re.M | re.I)
    has_row = False
    if golden:
        nxt = re.search(r"^##\s", text[golden.end():], re.M)
        block = text[golden.end(): golden.end() + nxt.start()] if nxt else text[golden.end():]
        wanted = [t.lower() for t in tiers] + [missing.lower()]
        has_row = any(any(any(w in c.lower() for w in wanted) for c in row)
                      for header, rows, _ in tables(block) if any("tier" in h.lower() for h in header) for row in rows)
    if not has_row:
        row = ("\n\n| Metric | Segment | Period | Golden value | Tier | Source (link + page / tab) | Data as of |\n"
               "|--------|---------|--------|--------------|------|----------------------------|------------|\n"
               f"| {title} | Total | to confirm | — | {missing} | to confirm (imported; no published value recorded) | — |\n")
        if golden:
            text = text[:golden.end()] + row + text[golden.end():]
        else:
            text = text.rstrip("\n") + "\n\n## Golden metrics — you have the right numbers if…" + row
        fixes.append(f"added a `{missing}` golden-metric row")
    if not re.search(r"^##\s+Reference implementation", text, re.M | re.I):
        text = text.rstrip("\n") + "\n\n## Reference implementation\n\n- **Full SQL:** in this file (below).\n" \
            if "```sql" in text else text.rstrip("\n") + "\n\n## Reference implementation\n\nTo confirm: no SQL in the source.\n"
        fixes.append("added a Reference implementation section")
    return text, fixes


def import_canonical(repo: Repo, source: Path, domain: str, dry_run: bool = False) -> Report:
    report = Report()
    if domain not in [d["slug"] for d in repo.domains]:
        raise ValueError(f"Unknown domain `{domain}`; add it first: storylens add-domain \"<Name>\"")
    files = [source] if source.is_file() else sorted(p for p in source.glob("*.md")
                                                     if p.name.lower() not in ("readme.md", "index.md", "changelog.md"))
    dest = repo.root / "canonical-queries" / domain
    written = []
    domain_name = next(d["name"] for d in repo.domains if d["slug"] == domain)
    for path in files:
        rel = Path("canonical-queries") / domain / path.name
        if (repo.root / rel).exists():
            report.skipped.append(f"{rel.as_posix()} (already exists)")
            continue
        text = path.read_text(encoding="utf-8-sig")
        title = (re.search(r"^#\s+(.*)$", text, re.M) or [None, path.stem.replace("-", " ").capitalize()])[1]
        text, fixes = _patch_canonical(text, title.strip(), repo.tiers, repo.missing_label)
        sql_links = sorted({t for t in re.findall(r"\]\(<?([^)>]+\.sql)>?\)", text) if not re.match(r"https?:", t)})
        report.created.append(rel.as_posix() + (f" ({'; '.join(fixes)})" if fixes else ""))
        if dry_run:
            continue
        dest.mkdir(parents=True, exist_ok=True)
        (repo.root / rel).write_text(text, encoding="utf-8")
        written.append(repo.root / rel)
        for link in sql_links:
            src_sql, dst_sql = (path.parent / link).resolve(), (dest / link)
            if src_sql.is_file() and not dst_sql.exists():
                dst_sql.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src_sql, dst_sql)
                report.created.append(dst_sql.relative_to(repo.root).as_posix())
        status = re.search(r"\*\*Golden tier:\*\*\s*([^|\n]*)", text)
        tied = re.search(r"\*\*Last tied out:\*\*\s*([^|\n]*)", text)
        _index_row(repo.root / "canonical-queries" / "index.md",
                   f"| {domain_name} | [{title.strip()}]({domain}/{path.name}) | {_clean(status.group(1)) if status else '—'} "
                   f"| {_clean(tied.group(1)) if tied else '—'} |")
    _finish(written, report, repo)
    return report


# ── Knowledge ───────────────────────────────────────────────────────────────────────────────────────
def import_knowledge(repo: Repo, source: Path, domain: str, into: str, section: str | None = None,
                     dry_run: bool = False) -> Report:
    report = Report()
    if domain not in [d["slug"] for d in repo.domains]:
        raise ValueError(f"Unknown domain `{domain}`; add it first: storylens add-domain \"<Name>\"")
    target = repo.root / "knowledge" / "domains" / domain / KNOWLEDGE_FILES[into]
    text = source.read_text(encoding="utf-8-sig")
    if section:
        found = find_section(text, section)
        if found is None:
            raise ValueError(f"No heading containing {section!r} in {source.name}")
        _, title, body = found
    else:
        title, body = source.stem, text
    block = (f"\n\n## Imported: {title}\n\n> Imported as-is from `{source.name}` on {date.today().isoformat()}. "
             f"Review it, move what's still true into the sections above, then delete this block.\n\n"
             f"{demote(body.strip(), 3)}\n")
    rel = target.relative_to(repo.root).as_posix()
    if title and f"## Imported: {title}\n" in (target.read_text(encoding="utf-8") if target.is_file() else ""):
        report.skipped.append(f"{rel} (already has `{title}`)")
        return report
    report.merged.append(f"{rel} <- {title}")
    if not dry_run:
        target.write_text(target.read_text(encoding="utf-8").rstrip("\n") + block, encoding="utf-8")
        _finish([target], report, repo)
    return report
