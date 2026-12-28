"""`storylens update`: bring the latest StoryLens template into a team folder, keeping the team's content.

Two methods, chosen automatically:
- **merge** (`copier update`): the template is in Git and this folder is tracked by Git with a saved version.
  Template changes are merged, even into files the team edited; clashes are marked for review.
- **replace** (`copier recopy`): otherwise (for example while the template is a plain folder).
  StoryLens core files are replaced with the latest version. Team-owned files are created once and never
  overwritten, and files the template doesn't produce (knowledge, dictionaries, queries) are never touched.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from storylens.config import ANSWERS_FILE, Repo

MERGE, REPLACE = "update", "recopy"
CONFLICT = re.compile(r"^<{7} ", re.M)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    except OSError:
        return None


def tracked_by_git(root: Path) -> bool:
    result = _git(root, "rev-parse", "--show-toplevel")
    return bool(result and result.returncode == 0 and Path(result.stdout.strip()).resolve() == root.resolve())


def has_saved_version(root: Path) -> bool:
    result = _git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    return bool(result and result.returncode == 0)


def unsaved_changes(root: Path) -> list[str]:
    result = _git(root, "status", "--porcelain")
    return [line for line in (result.stdout.splitlines() if result else []) if line.strip()]


def choose_method(repo: Repo, template_changed: bool) -> tuple[str, str]:
    """(copier command, plain-language reason)."""
    if template_changed:
        return REPLACE, ("the template location or the saved-answer format changed, so StoryLens files are "
                         "replaced this time (your team files are kept)")
    if not repo.answers.get("_commit"):
        return REPLACE, ("this folder has not yet been updated from a versioned (Git) template, so StoryLens files "
                         "are replaced this time and later updates can merge (your team files are kept)")
    if not tracked_by_git(repo.root) or not has_saved_version(repo.root):
        return REPLACE, ("this team folder is not tracked by Git with a saved version, so StoryLens files are "
                         "replaced rather than merged (your team files are kept)")
    return MERGE, "the template and this folder are both in Git, so template changes are merged"


def set_template_location(repo: Repo, location: str) -> None:
    path = repo.root / ANSWERS_FILE
    text = path.read_text(encoding="utf-8")
    line = f"_src_path: {json.dumps(location)}"
    new, count = re.subn(r"^_src_path:.*$", lambda _: line, text, count=1, flags=re.M)
    if not count:
        new = text.rstrip("\n") + "\n" + line + "\n"
    path.write_text(new, encoding="utf-8")


LIST_ANSWERS = ("db_platforms", "ai_tools")
# (pattern, replacement) for text StoryLens itself wrote into team-owned files in older versions.
STALE_TEXT = (
    (re.compile(r"^# Platforms selected at deployment:.*\n?", re.M), ""),
    (re.compile(r"# short name used in code: storylens\.db\.connect\(\"[^\"]*\"\)"),
     "# short name; table files live in data-dictionaries/<name>/"),
    (re.compile(r"Each person stores their own credentials in\n# their operating system's keyring "
                r"\(`storylens secrets set <connection>`\), or uses single sign-on\."),
     "Each person signs in with their own credentials,\n# in their own tools."),
    (re.compile(r"^# Database connections — added by the setup agent \(/onboard, /add-database\)\.", re.M),
     "# Database connections — added by the StoryLens Setup agent, or by hand."),
)


def office_packages_missing() -> list[str]:
    return [name for module, name in (("pptx", "python-pptx"), ("openpyxl", "openpyxl"))
            if importlib.util.find_spec(module) is None]


def ensure_office_packages(repo: Repo) -> list[str]:
    """Install the PowerPoint/Excel packages agents need, when the team builds decks or workbooks."""
    if not (repo.answers.get("output_powerpoint", True) or repo.answers.get("output_excel", True)):
        return []
    if not office_packages_missing():
        return []
    target = f"{repo.root / 'tools' / 'storylens'}[office]"
    result = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "-e", target],
                            capture_output=True, text=True)
    if result.returncode == 0:
        return ["Installed the PowerPoint and Excel packages agents use (python-pptx, openpyxl)"]
    return [f'Could not install the PowerPoint and Excel packages. Run: pip install -e "{target}"']


def tidy_team_files(repo: Repo) -> list[str]:
    """Update lines StoryLens itself wrote into team-owned files in older versions and that went stale."""
    path = repo.root / "storylens.yaml"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    new = text
    for pattern, replacement in STALE_TEXT:
        new = pattern.sub(replacement, new)
    if new == text:
        return []
    path.write_text(new, encoding="utf-8")
    return ["Updated outdated StoryLens comments in storylens.yaml"]


def convert_list_answers(repo: Repo) -> list[str]:
    """Older team repos saved some answers as YAML lists; the questionnaire now expects comma-separated text."""
    path = repo.root / ANSWERS_FILE
    text = path.read_text(encoding="utf-8")
    converted = []
    for key in LIST_ANSWERS:
        value = repo.answers.get(key)
        if not isinstance(value, list):
            continue
        joined = ", ".join(str(v) for v in value)
        text, count = re.subn(rf"^{key}:[ \t]*(?:\[[^\n]*\]|\n(?:[ \t]*-[^\n]*\n?)+)",
                              lambda m: f"{key}: {joined}" + ("\n" if m.group(0).endswith("\n") else ""),
                              text, count=1, flags=re.M)
        if count:
            converted.append(key)
    if converted:
        path.write_text(text, encoding="utf-8")
    return converted


def _digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _conflicted_files(root: Path) -> list[str]:
    result = _git(root, "diff", "--name-only")
    found = []
    for name in (result.stdout.splitlines() if result else []):
        path = root / name
        try:
            if path.is_file() and CONFLICT.search(path.read_text(encoding="utf-8", errors="replace")):
                found.append(name)
        except OSError:
            continue
    return found


def _say(message: str) -> None:
    print(message, flush=True)


def run_update(repo: Repo, template: str | None = None, change_answers: bool = False, vcs_ref: str | None = None,
               assume_yes: bool = False, out: Callable[[str], None] = _say,
               ask: Callable[[str], str] | None = None) -> int:
    if importlib.util.find_spec("copier") is None:
        out("Copier is not installed in this environment. Run: pip install \"copier>=9.4\"")
        return 1

    in_git = tracked_by_git(repo.root)
    if in_git and (changes := unsaved_changes(repo.root)):
        out("This team folder has unsaved changes. Save them first so the update can be reviewed and undone:")
        out("  git add -A")
        out('  git commit -m "save work before StoryLens update"')
        out(f"({len(changes)} changed file(s); see `git status`.)")
        return 1

    if template:
        set_template_location(repo, template)
        repo = Repo.load(repo.root)
    converted = convert_list_answers(repo)
    if converted:
        out(f"Converted saved answers to the current format: {', '.join(converted)}.")
        repo = Repo.load(repo.root)
    source = repo.answers.get("_src_path")
    if not source:
        out(f"{ANSWERS_FILE} does not say where the template is. Run: storylens update --template <folder or Git URL>")
        return 1

    method, reason = choose_method(repo, template_changed=bool(template or converted))
    out(f"Template: {source}")
    out(f"Method:   {'merge' if method == MERGE else 'replace'} ({reason}).")

    if not in_git:
        out("This folder is not tracked by Git, so the update cannot be undone automatically.")
        if not assume_yes:
            try:
                answer = (ask or input)("Continue? [y/N] ").strip().lower()
            except EOFError:
                answer = ""
                out("\nNo answer received. Run again with --yes to continue without asking.")
            if not answer.startswith("y"):
                out("Nothing was changed.")
                return 1

    pyproject = repo.root / "tools" / "storylens" / "pyproject.toml"
    before = _digest(pyproject)

    cmd = [sys.executable, "-m", "copier", method]
    if not change_answers:
        cmd.append("--defaults")
    if method == REPLACE:
        cmd.append("--overwrite")
    if vcs_ref:
        cmd += ["--vcs-ref", vcs_ref]
    cmd.append(str(repo.root))
    out("Updating StoryLens files" + (" (answer the questions; press Enter to keep an answer)" if change_answers else "") + "...")
    result = subprocess.run(cmd, cwd=repo.root)
    if result.returncode != 0:
        out("The template update failed; see the messages above. Nothing after this step was run.")
        return result.returncode

    if _digest(pyproject) != before:
        out(f'The StoryLens command-line tool changed. Reinstall it: pip install -e "{repo.root / "tools" / "storylens"}"')

    # The follow-up steps are defined by the newly updated code, so run them in a fresh process.
    out("\nFinishing with the updated StoryLens tool...")
    status = subprocess.run([sys.executable, "-m", "storylens", "post-update", "--path", str(repo.root)],
                            cwd=repo.root).returncode
    problem = "The finishing steps reported problems (see above); fix them before saving the update."

    if in_git:
        conflicts = _conflicted_files(repo.root)
        if conflicts:
            out("\nSome files have both your changes and template changes. Look for lines starting with "
                "<<<<<<< in:")
            out("\n".join(f"  {name}" for name in conflicts))
            status = status or 1
            problem = "Resolve the marked files before saving the update."
        out("\nReview the changes with `git diff`, then save them: git add -A; git commit -m \"Update StoryLens\"")
    out("\nStoryLens was updated." if status == 0 else f"\nStoryLens was updated. {problem}")
    return status
