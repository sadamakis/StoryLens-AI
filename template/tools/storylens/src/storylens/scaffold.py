from __future__ import annotations

import re
from pathlib import Path

import yaml

from storylens.config import CONFIG_FILE, Repo, slugify

DOMAIN_FILES = ("README.md", "business-rules.md", "metrics.md", "gotchas.md", "stakeholders.md")


def scaffold(repo: Repo) -> list[Path]:
    """Create missing domain folders and files, and the brand/ folder, from the core templates. Never overwrites."""
    from storylens.brand import ensure_brand

    template_dir = repo.root / ".storylens" / "templates" / "domain"
    created = []
    for domain in repo.domains:
        target = repo.root / "knowledge" / "domains" / domain["slug"]
        target.mkdir(parents=True, exist_ok=True)
        for name in DOMAIN_FILES:
            dest = target / name
            source = template_dir / name
            if dest.exists() or not source.is_file():
                continue
            text = source.read_text(encoding="utf-8")
            text = text.replace("[[DOMAIN_NAME]]", domain["name"]).replace("[[DOMAIN_SLUG]]", domain["slug"])
            dest.write_text(text, encoding="utf-8")
            created.append(dest)
    return created + ensure_brand(repo)


def add_domain(repo: Repo, name: str) -> str:
    """Append a domain to storylens.yaml (keeping comments) and return its slug."""
    name = name.strip()
    slug = slugify(name)
    if not slug:
        raise ValueError("Domain name must contain letters or digits.")
    if any(d["slug"] == slug for d in repo.domains):
        raise ValueError(f"Domain `{slug}` already exists.")

    path = repo.root / CONFIG_FILE
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r"^domains:\s*(\[\s*\])?\s*(#.*)?$", line)), None)
    if start is None:
        raise ValueError("Could not find a top-level `domains:` key in storylens.yaml.")

    entry = [f"  - name: {yaml.safe_dump(name, default_style=chr(34)).strip()}", f'    slug: "{slug}"']
    if "[" in lines[start]:
        lines[start] = "domains:"
        insert_at = start + 1
    else:
        insert_at = start + 1
        for i in range(start + 1, len(lines)):
            if not lines[i].strip():
                continue
            if lines[i].startswith((" ", "\t", "-")):
                insert_at = i + 1
            else:
                break
    new_text = "\n".join(lines[:insert_at] + entry + lines[insert_at:]) + "\n"

    parsed = yaml.safe_load(new_text)
    slugs = [d.get("slug") for d in parsed.get("domains", []) if isinstance(d, dict)]
    if slug not in slugs:
        raise ValueError("Could not add the domain safely; edit storylens.yaml by hand.")
    path.write_text(new_text, encoding="utf-8")
    return slug
