from __future__ import annotations

import os
import subprocess
from pathlib import Path

EXCLUDED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ipynb_checkpoints",
                 ".storylens-local"}
TEXT_SUFFIXES = {
    ".md", ".txt", ".sql", ".py", ".ipynb", ".yaml", ".yml", ".json", ".toml", ".cfg", ".ini", ".csv",
    ".ps1", ".sh", ".bat", ".cmd", ".jinja", ".mdc", ".html", ".xml", ".r", ".js", ".ts", ".env",
}
OFFICE_SUFFIXES = {".docx", ".dotx", ".xlsx", ".xlsm", ".xltx", ".pptx", ".pptm", ".potx"}
MAX_TEXT_BYTES = 2_000_000


def _git_files(root: Path) -> list[Path] | None:
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=root, capture_output=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [root / p for p in out.decode("utf-8", "replace").split("\0") if p]


def _walk_files(root: Path) -> list[Path]:
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS and not d.endswith(".egg-info")]
        files.extend(Path(dirpath) / f for f in filenames)
    return files


def repo_files(root: Path, include_dev: bool = False) -> list[Path]:
    """Files to check: tracked + untracked-not-ignored when in a git repo, otherwise a filtered walk."""
    files = _git_files(root)
    if files is None:
        files = _walk_files(root)
    result = []
    for f in files:
        if not f.is_file():
            continue
        parts = f.relative_to(root).parts
        if any(p in EXCLUDED_DIRS or p.endswith(".egg-info") for p in parts):
            continue
        if not include_dev and parts and parts[0] == "dev":
            continue
        result.append(f)
    return sorted(result)


def read_text(path: Path) -> str | None:
    """Text content of a file, or None for binary/oversized files."""
    suffix = path.suffix.lower()
    if suffix and suffix not in TEXT_SUFFIXES and not path.name.startswith(".env"):
        return None
    try:
        if path.stat().st_size > MAX_TEXT_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", "replace")
