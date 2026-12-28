from __future__ import annotations

import json
import re
from pathlib import Path

from storylens.config import Repo
from storylens.report import Finding, error, warning

CHECK = "notebook"
DQ_PATTERN = re.compile(r"data[\s_-]*quality|\bdq\b|quality check", re.I)


def _source(cell: dict) -> str:
    src = cell.get("source", "")
    return "".join(src) if isinstance(src, list) else str(src)


def check_notebook(repo: Repo, path: Path, text: str) -> list[Finding]:
    rel = repo.rel(path)
    try:
        cells = json.loads(text).get("cells", [])
    except (json.JSONDecodeError, AttributeError):
        return [error(CHECK, rel, "not a valid notebook (JSON could not be parsed)")]
    if not cells:
        return [error(CHECK, rel, "notebook has no cells")]

    findings = []
    first = cells[0]
    if first.get("cell_type") != "markdown" or not _source(first).lstrip().startswith("#"):
        findings.append(error(CHECK, rel, "first cell must be a markdown title (`# ...`)"))

    for i in range(1, len(cells)):
        if cells[i].get("cell_type") == "code" and cells[i - 1].get("cell_type") == "code":
            findings.append(error(CHECK, rel, f"cells {i} and {i + 1} are consecutive code cells; "
                                              "add a markdown header between them"))
            break

    if not any(DQ_PATTERN.search(_source(c)) for c in cells):
        findings.append(error(CHECK, rel, "no data-quality section (a cell mentioning 'Data quality')"))

    code = [_source(c) for c in cells if c.get("cell_type") == "code"]
    if code and "import" not in code[0]:
        findings.append(warning(CHECK, rel, "recommended: put imports in the first code cell"))
    all_code = "\n".join(code)
    if re.search(r"connect\(", all_code) and not re.search(r"\.close\(\)|\bwith\b[^\n]*connect\(", all_code):
        findings.append(warning(CHECK, rel, "recommended: close database connections (`.close()` or a `with` block)"))
    return findings


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings = []
    for path in files:
        rel_parts = Path(repo.rel(path)).parts
        if path.suffix.lower() == ".ipynb" and rel_parts[0] != ".storylens" and path in texts:
            findings.extend(check_notebook(repo, path, texts[path]))
    return findings
