from __future__ import annotations

import re
from datetime import date

FENCE = re.compile(r"^(`{3,}|~{3,})")
ISO_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")


def without_code(text: str) -> str:
    """Blank out fenced code blocks and inline code, keeping line numbers stable."""
    out, fence = [], None
    for line in text.splitlines():
        m = FENCE.match(line.strip())
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            out.append("")
            continue
        if m:
            fence = m.group(1)
            out.append("")
            continue
        out.append(re.sub(r"`[^`]*`", "", line))
    return "\n".join(out)


def section(text: str, heading: str) -> str | None:
    """Body of the first `## <heading>` section (prefix match, case-insensitive), or None."""
    m = re.search(rf"^##\s+{re.escape(heading)}[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else None


def parse_table(block: str) -> list[dict[str, str]]:
    """Parse the first markdown table in a block into rows keyed by lower-cased header."""
    rows: list[list[str]] = []
    for line in block.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if rows:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        rows.append(cells)
    if len(rows) < 2:
        return []
    header = [h.lower() for h in rows[0]]
    return [dict(zip(header, r)) for r in rows[1:]]


def is_placeholder(value: str) -> bool:
    v = value.strip()
    return not v or bool(re.fullmatch(r"<[^>]*>", v)) or v.upper() in {"YYYY-MM-DD", "TBD"}


def parse_date(value: str) -> date | None:
    m = ISO_DATE.search(value or "")
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def line_of(text: str, pattern: str) -> int | None:
    m = re.search(pattern, text, re.M | re.I)
    return text[: m.start()].count("\n") + 1 if m else None
