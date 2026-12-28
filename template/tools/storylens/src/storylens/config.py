from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

CONFIG_FILE = "storylens.yaml"
ANSWERS_FILE = ".copier-answers.yml"
DEFAULT_TIERS = ["Gold", "Silver", "Bronze"]


def user_dir() -> Path:
    """Per-user StoryLens folder (personal preferences, machine config). Override with STORYLENS_HOME."""
    override = os.environ.get("STORYLENS_HOME")
    return Path(override) if override else Path.home() / ".storylens"


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def answer_list(value: Any) -> list[str]:
    """A multi-value setup answer: a comma-separated string (current) or a YAML list (older team repos)."""
    items = value if isinstance(value, list) else str(value or "").split(",")
    result: list[str] = []
    for item in items:
        text = str(item).strip().lower()
        if text and text not in result:
            result.append(text)
    return result


def find_repo_root(start: Path | None = None) -> Path | None:
    here = (start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        if (candidate / CONFIG_FILE).is_file():
            return candidate
    return None


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


@dataclass
class Repo:
    root: Path
    config: dict[str, Any]
    answers: dict[str, Any]

    @classmethod
    def load(cls, root: Path) -> "Repo":
        root = root.resolve()
        return cls(root=root, config=_load_yaml(root / CONFIG_FILE), answers=_load_yaml(root / ANSWERS_FILE))

    @property
    def domains(self) -> list[dict[str, str]]:
        result = []
        for item in self.config.get("domains") or []:
            if isinstance(item, dict) and item.get("name"):
                result.append({"name": str(item["name"]), "slug": str(item.get("slug") or slugify(str(item["name"])))})
            elif isinstance(item, str) and item.strip():
                result.append({"name": item.strip(), "slug": slugify(item)})
        return result

    @property
    def tiers(self) -> list[str]:
        tiers = (self.config.get("golden_metrics") or {}).get("tiers") or DEFAULT_TIERS
        return [str(t) for t in tiers]

    @property
    def missing_label(self) -> str:
        return str((self.config.get("golden_metrics") or {}).get("missing_label") or "Missing")

    @property
    def staleness_days(self) -> int:
        try:
            return int((self.config.get("validation") or {}).get("staleness_days") or 180)
        except (TypeError, ValueError):
            return 180

    @property
    def platforms(self) -> list[str]:
        return answer_list(self.answers.get("db_platforms"))

    @property
    def ai_tools(self) -> list[str]:
        return answer_list(self.answers.get("ai_tools"))

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()


def cloud_sync_provider(path: Path) -> str | None:
    """Return the cloud-sync service a path lives under (OneDrive, Dropbox, ...), or None."""
    resolved = str(path.resolve()).lower()
    for var in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        root = os.environ.get(var)
        if root and resolved.startswith(str(Path(root).resolve()).lower()):
            return "OneDrive"
    for part in (p.lower() for p in path.resolve().parts):
        if part.startswith("onedrive"):
            return "OneDrive"
        if part == "dropbox" or part.startswith("dropbox ("):
            return "Dropbox"
        if part in {"icloud drive", "iclouddrive", "mobile documents"}:
            return "iCloud Drive"
        if part in {"google drive", "googledrive", "my drive"}:
            return "Google Drive"
        if part in {"box", "box sync"}:
            return "Box"
        if part == "cloudstorage":
            return "a cloud storage provider"
    return None
