"""The team's deliverable templates: `brand/` (team-owned) seeded from `.storylens/brand/` (StoryLens defaults)."""
from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path

from storylens.config import Repo

CORE_DIR = Path(".storylens") / "brand"
TEAM_DIR = Path("brand")
KINDS = {
    "deck": {"suffixes": (".potx", ".pptx"), "marker": "ppt/presentation.xml", "default": "deck.potx",
             "answer": "output_powerpoint", "label": "PowerPoint"},
    "workbook": {"suffixes": (".xlsx", ".xltx"), "marker": "xl/workbook.xml", "default": "workbook.xlsx",
                 "answer": "output_excel", "label": "Excel"},
}


def wanted(repo: Repo, kind: str) -> bool:
    return bool(repo.answers.get(KINDS[kind]["answer"], True))


def current_file(repo: Repo, kind: str) -> Path | None:
    for suffix in KINDS[kind]["suffixes"]:
        path = repo.root / TEAM_DIR / f"{kind}{suffix}"
        if path.is_file():
            return path
    return None


def is_default(repo: Repo, kind: str) -> bool:
    current = current_file(repo, kind)
    default = repo.root / CORE_DIR / KINDS[kind]["default"]
    return bool(current and default.is_file() and current.read_bytes() == default.read_bytes())


def _set_theme_entry(repo: Repo, kind: str, filename: str) -> None:
    theme = repo.root / TEAM_DIR / "theme.yaml"
    if not theme.is_file():
        return
    text = theme.read_text(encoding="utf-8")
    new, count = re.subn(rf"^{kind}:[ \t]*[^\s#]*", f"{kind}: {filename}", text, count=1, flags=re.M)
    if not count:
        new = f"{kind}: {filename}\n" + text
    theme.write_text(new if new.endswith("\n") else new + "\n", encoding="utf-8")


def ensure_brand(repo: Repo) -> list[Path]:
    """Create missing pieces of brand/ from the StoryLens defaults. Never overwrites."""
    created = []
    if not any(wanted(repo, kind) for kind in KINDS):
        return created
    team = repo.root / TEAM_DIR
    core = repo.root / CORE_DIR
    if not core.is_dir():
        return created
    team.mkdir(exist_ok=True)
    theme = team / "theme.yaml"
    if not theme.exists() and (core / "theme.yaml").is_file():
        shutil.copyfile(core / "theme.yaml", theme)
        created.append(theme)
    for kind, spec in KINDS.items():
        if wanted(repo, kind) and current_file(repo, kind) is None and (core / spec["default"]).is_file():
            target = team / spec["default"]
            shutil.copyfile(core / spec["default"], target)
            _set_theme_entry(repo, kind, spec["default"])
            created.append(target)
    return created


def check_file(kind: str, path: Path) -> str | None:
    spec = KINDS[kind]
    if not path.is_file():
        return f"{path} does not exist"
    if path.suffix.lower() not in spec["suffixes"]:
        return f"{spec['label']} template must be one of: {', '.join(spec['suffixes'])}"
    try:
        with zipfile.ZipFile(path) as archive:
            if spec["marker"] not in archive.namelist():
                return f"{path.name} does not look like a {spec['label']} file"
    except zipfile.BadZipFile:
        return f"{path.name} is not a valid {spec['label']} file (it may be an older format or password-protected)"
    return None


def use(repo: Repo, kind: str, source: Path) -> str:
    problem = check_file(kind, source)
    if problem:
        raise ValueError(problem)
    team = repo.root / TEAM_DIR
    team.mkdir(exist_ok=True)
    for suffix in KINDS[kind]["suffixes"]:
        old = team / f"{kind}{suffix}"
        if old.exists():
            old.unlink()
    target = team / f"{kind}{source.suffix.lower()}"
    shutil.copyfile(source, target)
    _set_theme_entry(repo, kind, target.name)
    note = ""
    if kind == "deck" and current_mapping(repo):
        write_mapping(repo, {})  # the old mapping named the previous template's layouts
        note = " The old layout mapping was removed: run `storylens brand layouts`."
    return f"Using your {KINDS[kind]['label']} template: {repo.rel(target)} (copied from {source}).{note}"


def reset(repo: Repo, kind: str) -> str:
    default = repo.root / CORE_DIR / KINDS[kind]["default"]
    if not default.is_file():
        raise ValueError(f"StoryLens default {KINDS[kind]['label']} template not found in {CORE_DIR}")
    return use(repo, kind, default).replace("Using your", "Back to the neutral StoryLens")


# ── Layout mapping for company decks ────────────────────────────────────────────────────────────────
STORYLENS_LAYOUTS = ["Title", "Section", "Title and Content", "Two Columns", "Comparison", "Chart", "Table",
                     "Key Numbers", "Title Only", "Closing", "Blank"]
# Likely names in company templates (built-in Office names first), most specific first.
LAYOUT_HINTS = {
    "Title": ["title slide", "title"], "Section": ["section header", "section", "divider"],
    "Title and Content": ["title and content", "content"],
    "Two Columns": ["two content", "two column", "2 column content", "2 column"],
    "Comparison": ["comparison", "two column", "2 column"], "Chart": ["chart", "title only"], "Table": ["table", "title only"],
    "Key Numbers": ["key numbers", "kpi", "big number", "title only"], "Title Only": ["title only"],
    "Closing": ["closing", "end", "thank", "title slide"], "Blank": ["blank"],
}


def deck_layouts(repo: Repo) -> list[str]:
    path = current_file(repo, "deck")
    if path is None:
        raise ValueError("No deck template in brand/: run `storylens scaffold` or `storylens brand use --deck <file>`")
    from storylens.office import open_deck

    return [layout.name for layout in open_deck(path).slide_layouts]


def suggest_layouts(names: list[str]) -> dict[str, str | None]:
    lowered = {n.lower(): n for n in names}
    out = {}
    for wanted in STORYLENS_LAYOUTS:
        match = lowered.get(wanted.lower())
        if not match:
            for hint in LAYOUT_HINTS[wanted]:
                match = next((n for low, n in lowered.items() if low == hint), None) or \
                    next((n for low, n in lowered.items() if hint in low), None)
                if match:
                    break
        out[wanted] = match
    return out


def current_mapping(repo: Repo) -> dict:
    theme = repo.root / TEAM_DIR / "theme.yaml"
    if not theme.is_file():
        return {}
    import yaml

    return (yaml.safe_load(theme.read_text(encoding="utf-8")) or {}).get("layouts") or {}


def write_mapping(repo: Repo, mapping: dict[str, str]) -> None:
    import json

    theme = repo.root / TEAM_DIR / "theme.yaml"
    text = theme.read_text(encoding="utf-8") if theme.is_file() else ""
    text = re.sub(r"^layouts:.*\n(?:[ \t]+.*\n?)*", "", text, flags=re.M).rstrip("\n") + "\n"
    if mapping:
        block = ["layouts:   # StoryLens layout name -> layout name in the team's deck template"]
        block += [f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in mapping.items()]
        text += "\n".join(block) + "\n"
    theme.write_text(text, encoding="utf-8")


def layouts_report(repo: Repo, write: bool = False) -> list[str]:
    names = deck_layouts(repo)
    mapping, suggested = current_mapping(repo), suggest_layouts(names)
    lines = [f"Layouts in the team's deck: {', '.join(names)}", ""]
    new_mapping = {}
    for wanted in STORYLENS_LAYOUTS:
        if wanted in names:
            lines.append(f"  {wanted:<18} -> {wanted} (same name)")
            continue
        chosen = mapping.get(wanted) or suggested[wanted]
        state = "mapped" if mapping.get(wanted) else ("suggested" if chosen else
                                                       "no match: map it by hand, or don't use this layout")
        lines.append(f"  {wanted:<18} -> {chosen or '-'} ({state})")
        if chosen:
            new_mapping[wanted] = chosen
    if write:
        write_mapping(repo, new_mapping)
        lines += ["", f"Saved {len(new_mapping)} mapping(s) in brand/theme.yaml under `layouts:`."]
    elif any(w not in names and not mapping.get(w) for w in STORYLENS_LAYOUTS):
        lines += ["", "Save the suggestions with: storylens brand layouts --write (then adjust brand/theme.yaml)."]
    return lines


def status(repo: Repo) -> list[str]:
    lines = []
    for kind, spec in KINDS.items():
        if not wanted(repo, kind):
            lines.append(f"{spec['label']}: not used by this team (switched off at setup)")
            continue
        current = current_file(repo, kind)
        if current is None:
            lines.append(f"{spec['label']}: missing; run `storylens scaffold` to restore the neutral template")
        else:
            origin = "neutral StoryLens template" if is_default(repo, kind) else "team's own template"
            lines.append(f"{spec['label']}: {repo.rel(current)} ({origin})")
    return lines
