"""Read-only database access: `storylens query`, `storylens connect-test` and `storylens.db.connect()`.

Connections come from `storylens.yaml` (how to reach each database; never secrets). People sign in with their
usual method: Windows sign-in, single sign-on in the browser, a cloud CLI login, or a password/token kept in
the operating system's keychain (`storylens secrets set <connection>`). Usernames for connections that need
one are per person, in `~/.storylens/local.yaml`.

Read-only is enforced twice: every statement is checked before anything runs (reads, session settings and
temporary tables only), and the session is rolled back at the end.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from storylens.config import Repo, user_dir

KEYRING_SERVICE = "storylens"
PASSWORD_AUTH = {"password", "token"}


class ReadOnlyError(ValueError):
    """The SQL would change data or objects, so it is not run."""


class ConnectionSetupError(RuntimeError):
    """The connection can't be opened: missing driver, user, secret or settings."""


# ── Statements ──────────────────────────────────────────────────────────────────────────────────────
def split_statements(sql: str, platform: str = "") -> list[str]:
    """Split a script into statements on `;` (and `GO` lines on SQL Server), ignoring quotes and comments."""
    parts, buf, i, n = [], [], 0, len(sql)
    while i < n:
        two = sql[i:i + 2]
        if two == "--":
            j = sql.find("\n", i)
            j = n if j < 0 else j
        elif two == "/*":
            j = sql.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif sql[i] in "'\"":
            quote, j = sql[i], i + 1
            while j < n:
                if sql[j] == quote:
                    if j + 1 < n and sql[j + 1] == quote:
                        j += 2
                        continue
                    break
                j += 1
            j = min(j + 1, n)
        elif sql[i] == ";":
            parts.append("".join(buf))
            buf, i = [], i + 1
            continue
        else:
            j = i + 1
        buf.append(sql[i:j])
        i = j
    parts.append("".join(buf))
    if platform == "sqlserver":
        parts = [p for part in parts for p in re.split(r"^\s*GO\s*$", part, flags=re.M | re.I)]
    return [p.strip() for p in parts if code_only(p).strip()]


def code_only(sql: str, keep_strings: bool = False) -> str:
    """The SQL without comments (and without string contents unless keep_strings)."""
    pattern = r"--[^\n]*|/\*.*?\*/" if keep_strings else r"--[^\n]*|/\*.*?\*/|'(?:[^']|'')*'"
    return re.sub(pattern, lambda m: "''" if m.group(0).startswith("'") else " ", sql, flags=re.S)


READ_FIRST_WORDS = {"SELECT", "WITH", "SET", "DECLARE", "SHOW", "DESCRIBE", "DESC", "EXPLAIN", "VALUES", "USE",
                    "PRINT"}
WRITE_WORDS = re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|TRUNCATE|DROP|ALTER|CREATE|GRANT|REVOKE|EXEC|EXECUTE|"
                         r"CALL|COPY|UNLOAD|PUT|REMOVE|REPLACE\s+INTO|UPSERT)\b", re.I)
TEMP_DROP_IF = re.compile(r"^IF\s+OBJECT_ID\s*\(\s*N?'tempdb\.\.(#\w+)'\s*(?:,\s*N?'U'\s*)?\)\s+IS\s+NOT\s+NULL\s+"
                          r"DROP\s+TABLE\s+(#\w+)$", re.I | re.S)


def _is_temp(name: str, temps: set[str]) -> bool:
    name = name.strip().strip("[]\"`").lower()
    return name.startswith("#") or name.startswith("@") or name in temps


def _writes_temp_only(code: str, verb: str, temps: set[str]) -> bool:
    """UPDATE/DELETE is allowed when its target is a temporary table, directly or through an alias
    (`UPDATE b SET … FROM #Base b`, `DELETE b FROM #Base AS b JOIN …`)."""
    if verb == "UPDATE":
        target = re.match(r"UPDATE\s+(?:TOP\s*\(\s*\d+\s*\)\s+)?([#@\w\".\[\]]+)", code, re.I)
    else:
        target = re.match(r"DELETE\s+(?:TOP\s*\(\s*\d+\s*\)\s+)?(?:FROM\s+)?([#@\w\".\[\]]+)", code, re.I)
    if not target:
        return False
    name = target.group(1)
    if _is_temp(name, temps):
        return True
    alias = name.strip("[]\"").lower()
    for table, found in re.findall(r"\b(?:FROM|JOIN)\s+([#@\w\".\[\]]+)(?:\s+AS)?\s+(\w+)", code, re.I):
        if found.lower() == alias and _is_temp(table, temps):
            return True
    return False


def read_only_problems(sql: str, platform: str = "") -> list[str]:
    """Why the script isn't read-only (empty when it is). Temporary tables are allowed."""
    problems, temps = [], set()
    for number, statement in enumerate(split_statements(sql, platform), start=1):
        code = " ".join(code_only(statement).split())
        first = code.split(" ", 1)[0].upper()
        label = f"statement {number} ({' '.join(code.split()[:4])} …)"
        if first == "IF" and TEMP_DROP_IF.match(" ".join(code_only(statement, keep_strings=True).split())):
            continue
        if first in ("SELECT", "WITH"):
            into = re.search(r"\bINTO\s+([#@\w\[\]\".]+)", code, re.I)
            if into and not _is_temp(into.group(1), temps):
                problems.append(f"{label}: SELECT … INTO creates a permanent table")
            elif WRITE_WORDS.search(code.replace(into.group(0), "") if into else code):
                problems.append(f"{label}: contains a data-changing keyword")
            continue
        if first == "CREATE":
            temp = re.match(r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:LOCAL\s+|GLOBAL\s+)?(?:TEMP|TEMPORARY)\s+TABLE\s+"
                            r"(?:IF\s+NOT\s+EXISTS\s+)?([\w\".\[\]]+)", code, re.I)
            hashed = re.match(r"CREATE\s+TABLE\s+(#\w+)", code, re.I)
            if temp or hashed:
                temps.add((temp or hashed).group(1).strip("[]\"").lower())
                continue
            problems.append(f"{label}: only temporary tables can be created")
            continue
        if first == "DROP":
            target = re.match(r"DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?([#\w\".\[\]]+)", code, re.I)
            if not (target and _is_temp(target.group(1), temps)):
                problems.append(f"{label}: only temporary tables can be dropped")
            continue
        if first == "INSERT":
            target = re.match(r"INSERT\s+(?:INTO\s+)?([#@\w\".\[\]]+)", code, re.I)
            if not (target and _is_temp(target.group(1), temps)):
                problems.append(f"{label}: only temporary tables can be written to")
            continue
        if first in ("UPDATE", "DELETE"):
            if not _writes_temp_only(code, first, temps):
                problems.append(f"{label}: only temporary tables can be changed")
            continue
        if first == "ALTER" and re.match(r"ALTER\s+SESSION\s+SET\b", code, re.I):
            continue
        if first in READ_FIRST_WORDS:
            if first in ("SET", "DECLARE", "USE", "PRINT") or not WRITE_WORDS.search(code):
                continue
        if WRITE_WORDS.match(first) or first in ("MERGE", "TRUNCATE", "GRANT", "REVOKE", "EXEC", "EXECUTE", "CALL"):
            problems.append(f"{label}: `{first}` statements are not allowed (read-only)")
        else:
            problems.append(f"{label}: starts with `{first}`, so it isn't a complete statement StoryLens can run "
                            "(it runs SELECT/WITH queries, session settings and temporary tables); is this a fragment?")
    return problems


def check_read_only(sql: str, platform: str = "") -> None:
    problems = read_only_problems(sql, platform)
    if problems:
        raise ReadOnlyError("Not run: StoryLens only runs read-only SQL.\n- " + "\n- ".join(problems))


# ── Connections ─────────────────────────────────────────────────────────────────────────────────────
def connection(repo: Repo, name: str) -> dict[str, Any]:
    for conn in repo.config.get("connections") or []:
        if isinstance(conn, dict) and conn.get("name") == name:
            return conn
    names = ", ".join(str(c.get("name")) for c in repo.config.get("connections") or [] if isinstance(c, dict))
    raise ConnectionSetupError(f"No connection named `{name}` in storylens.yaml (known: {names or 'none'}).")


def _secret_key(conn: dict) -> str:
    return f"{conn.get('name')}@{conn.get('host', '')}"


def _local() -> dict:
    path = user_dir() / "local.yaml"
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.is_file() else {}


def username(conn: dict) -> str | None:
    env = os.environ.get(f"STORYLENS_{str(conn.get('name')).upper().replace('-', '_')}_USER")
    return env or ((_local().get("connections") or {}).get(_secret_key(conn)) or {}).get("user")


def set_username(conn: dict, user: str) -> Path:
    path = user_dir() / "local.yaml"
    data = _local()
    data.setdefault("connections", {}).setdefault(_secret_key(conn), {})["user"] = user
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def _keyring():
    try:
        import keyring
    except ImportError as exc:
        raise ConnectionSetupError("Storing secrets needs the keyring package: "
                                   'pip install -e "tools/storylens[secrets]"') from exc
    return keyring


def secret(conn: dict) -> str | None:
    env = os.environ.get(f"STORYLENS_{str(conn.get('name')).upper().replace('-', '_')}_SECRET")
    return env or _keyring().get_password(KEYRING_SERVICE, _secret_key(conn))


def set_secret(conn: dict, value: str) -> None:
    _keyring().set_password(KEYRING_SERVICE, _secret_key(conn), value)


def clear_secret(conn: dict) -> bool:
    try:
        _keyring().delete_password(KEYRING_SERVICE, _secret_key(conn))
        return True
    except Exception:  # keyring raises backend-specific errors when nothing is stored
        return False


def _need(module: str, extra: str):
    import importlib

    try:
        return importlib.import_module(module)
    except ImportError as exc:
        raise ConnectionSetupError(f"The driver for this platform isn't installed: "
                                   f'pip install -e "tools/storylens[{extra}]"') from exc


def _need_user(conn: dict) -> str:
    user = username(conn)
    if not user:
        raise ConnectionSetupError(f"No username for `{conn.get('name')}` on this computer. "
                                   f"Run: storylens secrets set {conn.get('name')}")
    return user


def _need_secret(conn: dict) -> str:
    value = secret(conn)
    if not value:
        raise ConnectionSetupError(f"No password or token stored for `{conn.get('name')}`. "
                                   f"Run: storylens secrets set {conn.get('name')}")
    return value


def _sqlserver(conn: dict, root: Path):
    pyodbc = _need("pyodbc", "sqlserver")
    driver = conn.get("driver")
    if not driver:
        found = sorted((d for d in pyodbc.drivers() if re.match(r"ODBC Driver \d+ for SQL Server", d)),
                       key=lambda d: int(re.search(r"\d+", d).group()))
        if not found:
            raise ConnectionSetupError("No Microsoft ODBC Driver for SQL Server is installed (ODBC Driver 17 or 18).")
        driver = found[-1]
    parts = {"DRIVER": f"{{{driver}}}", "SERVER": conn.get("host"), "DATABASE": conn.get("database"),
             "ApplicationIntent": "ReadOnly"}
    auth = str(conn.get("auth", "integrated")).lower()
    if auth == "integrated":
        parts["Trusted_Connection"] = "yes"
    elif auth in PASSWORD_AUTH:
        parts["UID"], parts["PWD"] = _need_user(conn), _need_secret(conn)
    elif auth == "sso":
        parts["Authentication"], parts["UID"] = "ActiveDirectoryInteractive", _need_user(conn)
    else:
        raise ConnectionSetupError(f"Sign-in method `{auth}` isn't supported for SQL Server yet.")
    for key, value in (conn.get("options") or {}).items():
        parts[str(key)] = str(value)
    try:
        return pyodbc.connect(";".join(f"{k}={v}" for k, v in parts.items() if v is not None), autocommit=False)
    except pyodbc.Error as exc:
        if "certificate" in str(exc).lower():
            raise ConnectionSetupError(
                f"{driver} encrypts the connection by default, and this computer doesn't trust the server's "
                "certificate. Ask the database team which setting to use, then set it on the connection in "
                "storylens.yaml: `driver: \"ODBC Driver 17 for SQL Server\"` (the older driver's defaults), or "
                "`options: {TrustServerCertificate: \"yes\"}` (encrypted, certificate not checked). "
                f"Driver message: {exc}") from exc
        raise


def _snowflake(conn: dict, root: Path):
    sf = _need("snowflake.connector", "snowflake")
    args = {"account": conn.get("host"), "database": conn.get("database"), "user": _need_user(conn)}
    auth = str(conn.get("auth", "sso")).lower()
    if auth == "sso":
        args["authenticator"] = "externalbrowser"
    elif auth == "keypair":
        key = conn.get("private_key_file") or os.environ.get("STORYLENS_SNOWFLAKE_KEY_FILE")
        if not key:
            raise ConnectionSetupError("Key-pair sign-in needs `private_key_file` (a path on this computer).")
        args["private_key_file"] = str(Path(key).expanduser())
    elif auth in PASSWORD_AUTH:
        args["password"] = _need_secret(conn)
    for key in ("warehouse", "role", "schema"):
        if conn.get(key):
            args[key] = conn[key]
    return sf.connect(**args)


def _postgres(conn: dict, root: Path):
    psycopg = _need("psycopg", "postgres")
    args = {"host": conn.get("host"), "dbname": conn.get("database"), "user": username(conn)}
    if str(conn.get("auth", "")).lower() in PASSWORD_AUTH:
        args["password"] = _need_secret(conn)
    db = psycopg.connect(**{k: v for k, v in args.items() if v})
    db.read_only = True
    return db


def _databricks(conn: dict, root: Path):
    sql = _need("databricks.sql", "databricks")
    args = {"server_hostname": conn.get("host"), "http_path": conn.get("http_path")}
    if not args["http_path"]:
        raise ConnectionSetupError("Databricks connections need `http_path` (from the SQL warehouse's connection details).")
    if str(conn.get("auth", "sso")).lower() in PASSWORD_AUTH:
        args["access_token"] = _need_secret(conn)
    else:
        args["auth_type"] = "databricks-oauth"
    return sql.connect(**args)


def _sqlite(conn: dict, root: Path):
    import sqlite3

    path = Path(str(conn.get("database") or conn.get("host")))
    path = path if path.is_absolute() else root / path
    if not path.is_file():
        raise ConnectionSetupError(f"SQLite file not found: {path}")
    return sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)


CONNECTORS = {"sqlserver": _sqlserver, "snowflake": _snowflake, "postgres": _postgres,
              "databricks": _databricks, "sqlite": _sqlite}


def connect(name: str, repo: Repo | None = None):
    """A DB-API connection for a connection in storylens.yaml. Close it when done."""
    from storylens.config import find_repo_root

    if repo is None:
        root = find_repo_root()
        if root is None:
            raise ConnectionSetupError("No StoryLens repo found (no storylens.yaml here or above).")
        repo = Repo.load(root)
    conn = connection(repo, name)
    platform = str(conn.get("platform", "")).lower()
    if platform not in CONNECTORS:
        raise ConnectionSetupError(f"Running queries on `{platform}` isn't supported yet "
                                   f"(supported: {', '.join(sorted(CONNECTORS))}). Run the SQL in your own tool.")
    return CONNECTORS[platform](conn, repo.root)


# ── Running ─────────────────────────────────────────────────────────────────────────────────────────
@dataclass
class Result:
    columns: list[str]
    rows: list[tuple]
    truncated: bool


def _fetch(cursor, max_rows: int) -> Result:
    columns = [d[0] for d in cursor.description]
    rows = cursor.fetchmany(max_rows + 1)
    return Result(columns, [tuple(r) for r in rows[:max_rows]], len(rows) > max_rows)


def run(repo: Repo, name: str, sql: str, max_rows: int = 100_000) -> Result:
    """Run read-only SQL on a connection and return the last result set."""
    platform = str(connection(repo, name).get("platform", "")).lower()
    check_read_only(sql, platform)
    db = connect(name, repo)
    try:
        cursor, last = db.cursor(), None
        if platform == "sqlserver":
            for batch in re.split(r"^\s*GO\s*$", sql, flags=re.M | re.I):
                if not code_only(batch).strip():
                    continue
                cursor.execute("SET NOCOUNT ON;\n" + batch)
                while True:
                    if cursor.description:
                        last = _fetch(cursor, max_rows)
                    if not cursor.nextset():
                        break
        else:
            for statement in split_statements(sql, platform):
                cursor.execute(statement)
                if cursor.description:
                    last = _fetch(cursor, max_rows)
        if last is None:
            raise ValueError("The SQL ran but returned no result set (end the script with a SELECT).")
        return last
    finally:
        try:
            db.rollback()
        except Exception:  # some drivers have no transaction to roll back
            pass
        db.close()


def test_sql(platform: str) -> str:
    return "SELECT 1 FROM DUAL" if platform == "oracle" else "SELECT 1"
