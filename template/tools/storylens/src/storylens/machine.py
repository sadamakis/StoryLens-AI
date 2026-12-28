"""Per-machine registration: where this person's virtual environment lives, and their personal preferences.

Personal preferences live in one file, `~/.storylens/personal.md`, outside every repo. AI tools reliably read
files inside the open folder, so each team repo gets `.storylens-local/personal.md` (git-ignored): a hard link
to the same file (one file, two names), or a copy where linking is not possible. AGENTS.md tells every agent
to read it.
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import date
from pathlib import Path

import yaml

from storylens.config import Repo, user_dir

LOCAL_FILE = "local.yaml"
PERSONAL_FILE = "personal.md"
REPO_LOCAL_DIR = ".storylens-local"
OLD_VSCODE_LINK = "storylens-personal.instructions.md"


def vscode_user_dirs() -> list[Path]:
    """VS Code profile folders (stable and Insiders). STORYLENS_VSCODE_USER_DIRS overrides (tests)."""
    override = os.environ.get("STORYLENS_VSCODE_USER_DIRS")
    if override is not None:
        return [Path(p) for p in override.split(os.pathsep) if p]
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return [base / name / "User" for name in ("Code", "Code - Insiders") if (base / name / "User").is_dir()]


def remove_old_vscode_links() -> list[str]:
    """Earlier versions linked preferences into the VS Code profile; that applied them to every workspace."""
    removed = []
    for vscode_user in vscode_user_dirs():
        old = vscode_user / "prompts" / OLD_VSCODE_LINK
        if old.is_file():
            old.unlink()
            removed.append(f"Removed the earlier VS Code-wide link: {old}")
    return removed


def personal_link(repo: Repo) -> Path:
    return repo.root / REPO_LOCAL_DIR / PERSONAL_FILE


def personal_link_status(repo: Repo, personal: Path) -> str:
    """'linked', 'copy-in-sync', 'out-of-date' or 'missing'."""
    target = personal_link(repo)
    if not target.is_file() or not personal.is_file():
        return "missing"
    try:
        if os.path.samefile(target, personal):
            return "linked"
    except OSError:
        pass
    return "copy-in-sync" if target.read_bytes() == personal.read_bytes() else "out-of-date"


def link_into_repo(repo: Repo, personal: Path) -> str:
    target = personal_link(repo)
    if personal_link_status(repo, personal) == "linked":
        return f"Agents in this repo read your preferences: {repo.rel(target)}"
    target.parent.mkdir(parents=True, exist_ok=True)
    (target.parent / ".gitignore").write_text("# Personal, machine-only files. Never commit.\n*\n", encoding="utf-8")
    if target.exists():
        target.unlink()
    try:
        os.link(personal, target)
        return f"Linked your preferences into this repo for all AI tools: {repo.rel(target)}"
    except OSError:
        shutil.copyfile(personal, target)
        return (f"Copied your preferences into this repo: {repo.rel(target)} "
                "(after editing personal.md, run `storylens register-machine` again)")


def write_launchers(repo: Repo, venv: str) -> str:
    """Per-person shortcuts so agents can run StoryLens without activating a virtual environment."""
    folder = repo.root / REPO_LOCAL_DIR
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".gitignore").write_text("# Personal, machine-only files. Never commit.\n*\n", encoding="utf-8")
    candidates = [Path(venv) / "Scripts" / "python.exe", Path(venv) / "bin" / "python"]
    python = next((p for p in candidates if p.is_file()), Path(sys.executable))
    (folder / "storylens.cmd").write_text(f'@"{python}" -m storylens %*\r\n', encoding="utf-8")
    (folder / "python.cmd").write_text(f'@"{python}" %*\r\n', encoding="utf-8")
    for name, command in (("storylens", f'exec "{python}" -m storylens "$@"'), ("python", f'exec "{python}" "$@"')):
        posix = folder / name
        posix.write_text(f"#!/bin/sh\n{command}\n", encoding="utf-8", newline="\n")
        posix.chmod(0o755)
    return (f"Agents can run StoryLens and Python through {REPO_LOCAL_DIR}/storylens.cmd and python.cmd (Windows) "
            f"or {REPO_LOCAL_DIR}/storylens and python")


def launcher_ok(repo: Repo) -> bool:
    name = "storylens.cmd" if sys.platform == "win32" else "storylens"
    return (repo.root / REPO_LOCAL_DIR / name).is_file()


def register_machine(repo: Repo, venv: Path | None = None) -> list[str]:
    home = user_dir()
    home.mkdir(parents=True, exist_ok=True)
    actions = []

    local_path = home / LOCAL_FILE
    data = yaml.safe_load(local_path.read_text(encoding="utf-8")) if local_path.is_file() else None
    data = data if isinstance(data, dict) else {}
    repos = data.setdefault("repos", {})
    previous = repos.get(str(repo.root)) or {}
    venv_path = str(venv.resolve()) if venv else previous.get("venv") or sys.prefix
    repos[str(repo.root)] = {
        "venv": venv_path,
        "template": str(repo.answers.get("_src_path", "")),
        "registered": date.today().isoformat(),
    }
    local_path.write_text(
        "# StoryLens machine settings for this computer only. Never committed.\n"
        + yaml.safe_dump(data, sort_keys=True),
        encoding="utf-8",
    )
    actions.append(f"Recorded this repo and its virtual environment in {local_path}")

    personal = home / PERSONAL_FILE
    template = repo.root / ".storylens" / "templates" / PERSONAL_FILE
    if not personal.exists() and template.is_file():
        personal.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
        actions.append(f"Created your personal preferences file: {personal}")
    elif personal.exists():
        actions.append(f"Kept your existing personal preferences file: {personal}")
    if personal.is_file():
        actions.append(link_into_repo(repo, personal))
    actions.append(write_launchers(repo, venv_path))
    actions += remove_old_vscode_links()
    return actions
