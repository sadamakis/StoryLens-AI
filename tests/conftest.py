from __future__ import annotations

import os
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

import copier
import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI_SRC = ROOT / "template" / "tools" / "storylens" / "src"
sys.dont_write_bytecode = True
sys.path.insert(0, str(CLI_SRC))

BASE_DATA = {
    "company_name": "Example Co",
    "team_name": "Insights Team",
    "domains": "Sales, Customer Success",
    "db_platforms": "snowflake",
    "ai_tools": "copilot, claude",
    "git_host": "github",
    "agent_owner": "Test Owner",
}
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV}).stdout


def render(src: Path, dst: Path, vcs_ref: str | None = None, **overrides) -> Path:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        copier.run_copy(str(src), str(dst), data={**BASE_DATA, **overrides}, defaults=True, quiet=True, vcs_ref=vcs_ref)
    return dst


def run_cli(repo: Path, home: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(repo / "tools" / "storylens" / "src"), "STORYLENS_HOME": str(home),
           "STORYLENS_VSCODE_USER_DIRS": str(home / "vscode" / "User"),
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, "-m", "storylens", *args], cwd=repo, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8")


@pytest.fixture(scope="session")
def template_src(tmp_path_factory) -> Path:
    """A clean copy of the template (no .git, caches) so tests never depend on the working copy's git state."""
    dst = tmp_path_factory.mktemp("template") / "storylens"
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "*.egg-info"))
    return dst


@pytest.fixture
def no_git_index_sync(monkeypatch):
    # Copier calls git once per rendered file to sync executable bits. That is a no-op for destinations that
    # are not git repositories, but costs ~0.5 s per call on machines with slow process start-up.
    monkeypatch.setattr(copier._main.Worker, "_sync_git_index_executable_bit", lambda *a, **k: None)


@pytest.fixture
def home(tmp_path) -> Path:
    return tmp_path / "storylens-home"
