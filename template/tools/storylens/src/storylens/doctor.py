from __future__ import annotations

import importlib.util
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from storylens import __version__
from storylens.config import ANSWERS_FILE, Repo, cloud_sync_provider, user_dir
from storylens.machine import REPO_LOCAL_DIR, launcher_ok, personal_link_status

OK, WARN, FAIL, INFO = "OK", "WARN", "FAIL", "INFO"

DRIVERS = {
    "sqlserver": ("pyodbc", "sqlserver", "Also install Microsoft ODBC Driver 18 for SQL Server."),
    "snowflake": ("snowflake.connector", "snowflake", ""),
    "databricks": ("databricks.sql", "databricks", ""),
    "postgres": ("psycopg", "postgres", ""),
    "redshift": ("redshift_connector", "redshift", ""),
    "bigquery": ("google.cloud.bigquery", "bigquery", "Then sign in with: gcloud auth application-default login"),
    "oracle": ("oracledb", "oracle", ""),
}


@dataclass
class Result:
    status: str
    title: str
    detail: str = ""


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def run_doctor(repo: Repo | None) -> list[Result]:
    results: list[Result] = []
    v = sys.version_info
    results.append(Result(OK if v >= (3, 10) else FAIL, f"Python {v.major}.{v.minor}.{v.micro}",
                          "" if v >= (3, 10) else "StoryLens needs Python 3.10 or newer"))
    results.append(Result(INFO, f"StoryLens CLI {__version__}"))

    in_venv = sys.prefix != sys.base_prefix
    results.append(Result(OK if in_venv else WARN, "Virtual environment" + (f": {sys.prefix}" if in_venv else ""),
                          "" if in_venv else "Run StoryLens from a virtual environment (the bootstrap script creates one)"))
    if in_venv and (provider := cloud_sync_provider(Path(sys.prefix))):
        results.append(Result(WARN, f"Virtual environment is inside {provider}",
                              "Sync can lock or corrupt thousands of files; re-run bootstrap and pick a local folder"))

    git = shutil.which("git")
    results.append(Result(OK if git else WARN, "Git installed" if git else "Git not found",
                          "" if git else "Install Git to commit and receive StoryLens updates"))

    if repo is None:
        results.append(Result(FAIL, "No StoryLens repo found", "Run this inside a team repo (a folder with storylens.yaml)"))
        return results

    results.append(Result(OK if repo.config else FAIL, f"Team config: {repo.root / 'storylens.yaml'}",
                          "" if repo.config else "storylens.yaml is missing or not valid YAML"))
    if provider := cloud_sync_provider(repo.root):
        results.append(Result(WARN, f"Repo is inside {provider}",
                              "Git folders can be corrupted by sync; consider moving the repo to a local folder"))
    if git and not (repo.root / ".git").exists():
        results.append(Result(INFO, "Team folder is not tracked by Git",
                              "Optional; needed to share it with teammates and to merge StoryLens updates. "
                              "To start: git init, git add -A, git commit -m \"first version\""))

    if not repo.answers:
        results.append(Result(WARN, f"No {ANSWERS_FILE}", "`storylens update` cannot find the template"))
    else:
        src = str(repo.answers.get("_src_path", "?"))
        commit = repo.answers.get("_commit")
        is_url = "://" in src or src.startswith("git@")
        if not is_url and not Path(src).expanduser().exists():
            results.append(Result(WARN, f"StoryLens template not found: {src}",
                                  "Run: storylens update --template <new folder or Git URL>"))
        else:
            results.append(Result(OK, f"StoryLens template: {src}" + (f" @ {commit}" if commit else ""),
                                  "" if commit else "Template is not in Git: `storylens update` replaces StoryLens "
                                                    "files instead of merging them"))

    for d in repo.domains:
        if not (repo.root / "knowledge" / "domains" / d["slug"]).is_dir():
            results.append(Result(WARN, f"Domain folder missing: {d['slug']}", "Run: storylens scaffold"))

    personal = user_dir() / "personal.md"
    results.append(Result(OK if personal.is_file() else WARN, f"Personal preferences: {personal}",
                          "" if personal.is_file() else "Run: storylens register-machine (bootstrap does this)"))
    if personal.is_file():
        status = personal_link_status(repo, personal)
        if status in ("linked", "copy-in-sync"):
            results.append(Result(OK, f"Agents in this repo read your preferences ({REPO_LOCAL_DIR}/personal.md)"))
        else:
            results.append(Result(WARN, "Agents in this repo can't see your preferences",
                                  "Run: storylens register-machine"))
    results.append(Result(OK, f"Agents can run StoryLens ({REPO_LOCAL_DIR} shortcut)") if launcher_ok(repo)
                   else Result(WARN, "Agents can't run StoryLens commands (no shortcut in this repo)",
                               "Run: storylens register-machine"))
    if repo.answers.get("output_powerpoint", True) or repo.answers.get("output_excel", True):
        from storylens.update import office_packages_missing

        missing = office_packages_missing()
        results.append(Result(OK, "PowerPoint and Excel packages installed") if not missing
                       else Result(WARN, f"Missing packages for decks and workbooks: {', '.join(missing)}",
                                   f'Run: pip install -e "{repo.root / "tools" / "storylens"}[office]"'))
        from storylens.brand import status as brand_status

        for line in brand_status(repo):
            results.append(Result(WARN if "missing" in line else INFO, f"Template: {line}"))

    for platform in repo.platforms:
        if platform not in DRIVERS:
            continue
        module, extra, note = DRIVERS[platform]
        if _has_module(module):
            results.append(Result(OK, f"{platform} driver ({module})"))
        else:
            cmd = f'pip install -e "{repo.root / "tools" / "storylens"}[{extra}]"'
            results.append(Result(WARN, f"{platform} driver not installed ({module})", f"Run: {cmd}. {note}".strip()))
    if "sqlserver" in repo.platforms and _has_module("pyodbc"):
        results.append(_odbc_driver_result())
    return results


def _odbc_driver_result() -> Result:
    try:
        import pyodbc  # type: ignore[import-not-found]
        drivers = [d for d in pyodbc.drivers() if "SQL Server" in d]
    except Exception as exc:  # pyodbc can fail to load its native library
        return Result(WARN, "Could not list ODBC drivers", str(exc))
    if drivers:
        return Result(OK, f"ODBC drivers: {', '.join(drivers)}")
    return Result(WARN, "No SQL Server ODBC driver found", "Install Microsoft ODBC Driver 18 for SQL Server")


def render(results: list[Result]) -> str:
    lines = []
    for r in results:
        lines.append(f"{r.status:<4}  {r.title}")
        if r.detail:
            lines.append(f"      {r.detail}")
    fails = sum(r.status == FAIL for r in results)
    warns = sum(r.status == WARN for r in results)
    lines.append(f"\nStoryLens doctor: {fails} problem(s), {warns} warning(s).")
    return "\n".join(lines)
