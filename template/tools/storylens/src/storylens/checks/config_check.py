from __future__ import annotations

from pathlib import Path

from storylens.config import CONFIG_FILE, Repo, slugify
from storylens.report import Finding, error, warning

CHECK = "config"
KNOWN_PLATFORMS = {"sqlserver", "snowflake", "databricks", "postgres", "redshift", "bigquery", "oracle", "sqlite", "other"}
KNOWN_AUTH = {"integrated", "sso", "keypair", "password", "token", "cloud-cli"}
SECRET_KEYS = {"password", "pwd", "secret", "token", "api_key", "apikey", "private_key", "client_secret"}


def run(repo: Repo, files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings: list[Finding] = []
    cfg = repo.config
    if not cfg:
        return [error(CHECK, CONFIG_FILE, "storylens.yaml is missing, empty or not valid YAML")]

    for key in ("company", "team", "domains"):
        if not cfg.get(key):
            findings.append(error(CHECK, CONFIG_FILE, f"`{key}` is required"))

    slugs = [d["slug"] for d in repo.domains]
    for dup in sorted({s for s in slugs if slugs.count(s) > 1}):
        findings.append(error(CHECK, CONFIG_FILE, f"domain slug `{dup}` is used more than once"))
    for d in repo.domains:
        if d["slug"] != slugify(d["slug"]):
            findings.append(error(CHECK, CONFIG_FILE, f"domain slug `{d['slug']}` must be lowercase letters, digits and hyphens"))
        if not (repo.root / "knowledge" / "domains" / d["slug"]).is_dir():
            findings.append(error("domains", CONFIG_FILE, f"no folder for domain `{d['name']}`; run `storylens scaffold`"))

    names = []
    for i, conn in enumerate(cfg.get("connections") or []):
        where = f"connections[{i}]"
        if not isinstance(conn, dict):
            findings.append(error(CHECK, CONFIG_FILE, f"{where} must be a mapping"))
            continue
        leaked = sorted(k for k in conn if str(k).lower() in SECRET_KEYS)
        if leaked:
            findings.append(error(CHECK, CONFIG_FILE, f"{where} contains credential field(s) {', '.join(leaked)}; "
                                                      "remove them; StoryLens never stores credentials"))
        name = conn.get("name")
        if not name:
            findings.append(error(CHECK, CONFIG_FILE, f"{where} needs a `name`"))
        else:
            names.append(name)
        platform = str(conn.get("platform", "")).lower()
        if platform not in KNOWN_PLATFORMS:
            findings.append(error(CHECK, CONFIG_FILE, f"{where} platform `{platform}` is not one of "
                                                      f"{', '.join(sorted(KNOWN_PLATFORMS))}"))
        auth = str(conn.get("auth", "")).lower()
        if auth and auth not in KNOWN_AUTH:
            findings.append(warning(CHECK, CONFIG_FILE, f"{where} auth `{auth}` is not a known method "
                                                        f"({', '.join(sorted(KNOWN_AUTH))})"))
        if conn.get("read_only") is False:
            findings.append(warning(CHECK, CONFIG_FILE, f"{where} is not read-only; assistants should query with read-only access"))
    for dup in sorted({n for n in names if names.count(n) > 1}):
        findings.append(error(CHECK, CONFIG_FILE, f"connection name `{dup}` is used more than once"))

    for i, route in enumerate(cfg.get("routes") or []):
        where = f"routes[{i}]"
        if not isinstance(route, dict):
            findings.append(error(CHECK, CONFIG_FILE, f"{where} must be a mapping"))
            continue
        between = route.get("between") or []
        if not (isinstance(between, list) and len(between) == 2 and between[0] != between[1]):
            findings.append(error(CHECK, CONFIG_FILE, f"{where} `between` must list two different connections"))
            continue
        for name in between:
            if name not in names:
                findings.append(error(CHECK, CONFIG_FILE, f"{where} names unknown connection `{name}`"))
        if route.get("run_on") not in between:
            findings.append(error(CHECK, CONFIG_FILE, f"{where} `run_on` must be one of {between}"))
        for key in ("method", "reference"):
            if not str(route.get(key) or "").strip():
                findings.append(error(CHECK, CONFIG_FILE, f"{where} needs `{key}`"))

    if not repo.tiers:
        findings.append(error(CHECK, CONFIG_FILE, "golden_metrics.tiers needs at least one tier"))
    return findings
