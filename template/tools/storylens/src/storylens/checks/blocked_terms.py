"""Blocked-term scan. Terms are stored only as SHA-256 hashes, so the list never reveals the words it blocks.

Hashes obscure the terms but are not a security control: short common words can be guessed.
"""
from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path

from storylens.config import Repo
from storylens.files import OFFICE_SUFFIXES, read_text
from storylens.report import Finding, error

CHECK = "blocked-terms"
HASH_FILE = "blocked-terms.sha256"
MAX_WORDS = 3
TOKEN = re.compile(r"[a-z0-9]+")


def term_hash(term: str) -> str:
    return hashlib.sha256(" ".join(TOKEN.findall(term.lower())).encode("utf-8")).hexdigest()


def load_hashes(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    hashes = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        value = line.split("#", 1)[0].strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", value):
            hashes.add(value)
    return hashes


def _matches(text: str, hashes: set[str]) -> list[tuple[int, str]]:
    hits = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        tokens = TOKEN.findall(line.lower())
        for n in range(1, MAX_WORDS + 1):
            for i in range(len(tokens) - n + 1):
                digest = hashlib.sha256(" ".join(tokens[i:i + n]).encode("utf-8")).hexdigest()
                if digest in hashes:
                    hits.append((line_no, digest[:12]))
    return hits


def scan_path(root: Path, path: Path, hashes: set[str]) -> list[tuple[str, int | None, str]]:
    """(location, line, hash prefix) for each blocked term in the file name, text or Office XML parts."""
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
    hits = [(rel, None, h) for _, h in _matches(rel.replace("/", " "), hashes)]
    if path.suffix.lower() in OFFICE_SUFFIXES:
        try:
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if name.endswith((".xml", ".rels")):
                        xml = archive.read(name).decode("utf-8", "replace")
                        hits += [(f"{rel}!{name}", None, h) for _, h in _matches(xml, hashes)]
        except (zipfile.BadZipFile, OSError):
            pass
        return hits
    text = read_text(path)
    if text is not None:
        hits += [(rel, line, h) for line, h in _matches(text, hashes)]
    return hits


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    hashes = load_hashes(repo.root / HASH_FILE)
    if not hashes:
        return []
    findings = []
    for path in files:
        if path.name == HASH_FILE:
            continue
        for location, line, digest in scan_path(repo.root, path, hashes):
            findings.append(error(CHECK, location, f"blocked term found (hash {digest}…)", line))
    return findings
