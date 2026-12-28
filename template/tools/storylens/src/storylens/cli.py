from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from storylens import __version__
from storylens.config import Repo, find_repo_root


def _repo(path: str | None) -> Repo:
    root = find_repo_root(Path(path) if path else None)
    if root is None:
        raise SystemExit("No StoryLens repo found (no storylens.yaml here or in any parent folder).")
    return Repo.load(root)


def cmd_validate(args: argparse.Namespace) -> int:
    from storylens.checks import CHECKS, OPTIONAL_CHECKS, validate
    from storylens.report import ERROR, render_markdown, render_text

    only = [c.strip() for c in args.only.split(",")] if args.only else None
    known = {**CHECKS, **OPTIONAL_CHECKS}
    if only and (unknown := [c for c in only if c not in known]):
        raise SystemExit(f"Unknown check(s): {', '.join(unknown)}. Choose from: {', '.join(known)}")
    repo = _repo(args.path)
    findings, count = validate(repo, include_dev=args.include_dev, only=only)
    print(render_text(findings, count))
    if args.markdown_out:
        out = Path(args.markdown_out)
        with out.open("a", encoding="utf-8") as fh:
            fh.write(render_markdown(findings, count))
    failed = any(f.level == ERROR for f in findings) or (args.strict and findings)
    return 1 if failed else 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from storylens.doctor import FAIL, render, run_doctor

    root = find_repo_root(Path(args.path) if args.path else None)
    results = run_doctor(Repo.load(root) if root else None)
    print(render(results))
    return 1 if any(r.status == FAIL for r in results) else 0


def cmd_build(args: argparse.Namespace) -> int:
    from storylens.agents import build

    repo = _repo(args.path)
    result = build(repo, check=args.check)
    for problem in result.problems:
        print(f"FAIL  {problem}")
    verb = ("would write", "would remove") if args.check else ("wrote", "removed")
    for path in result.written:
        print(f"{verb[0]:<12} {path.as_posix()}")
    for path in result.removed:
        print(f"{verb[1]:<12} {path.as_posix()}")
    if args.check and result.changed:
        print("Generated agent files are out of date. Run: storylens build")
        return 1
    if not result.changed:
        print("Generated agent files are up to date.")
    return 1 if result.problems else 0


def cmd_post_update(args: argparse.Namespace) -> int:
    """Steps after the template files change. Runs in a fresh process, so the newly updated code defines them."""
    from storylens.update import ensure_office_packages, tidy_team_files

    repo = _repo(args.path)
    for action in tidy_team_files(repo) + ensure_office_packages(repo):
        print(action, flush=True)
    steps = [
        ("scaffold", cmd_scaffold, argparse.Namespace(path=args.path)),
        ("build", cmd_build, argparse.Namespace(path=args.path, check=False)),
        ("register-machine", cmd_register_machine, argparse.Namespace(path=args.path, venv=None)),
        ("validate", cmd_validate, argparse.Namespace(path=args.path, strict=False, include_dev=False, only=None,
                                                      markdown_out=None)),
    ]
    status = 0
    for name, func, step_args in steps:
        print(f"\n> storylens {name}", flush=True)
        status = func(step_args) or status
    return status


def cmd_update(args: argparse.Namespace) -> int:
    from storylens.update import run_update

    repo = _repo(args.path)
    return run_update(repo, template=args.template, change_answers=args.change_answers, vcs_ref=args.vcs_ref,
                      assume_yes=args.yes)


def cmd_scaffold(args: argparse.Namespace) -> int:
    from storylens.scaffold import scaffold

    repo = _repo(args.path)
    created = scaffold(repo)
    for path in created:
        print(f"created  {repo.rel(path)}")
    print(f"Scaffold complete: {len(created)} file(s) created for {len(repo.domains)} domain(s) and brand/.")
    return 0


def cmd_brand(args: argparse.Namespace) -> int:
    from storylens import brand

    repo = _repo(args.path)
    try:
        if args.action == "status":
            for line in brand.status(repo):
                print(line)
            return 0
        if args.action == "layouts":
            for line in brand.layouts_report(repo, write=args.write):
                print(line)
            return 0
        if args.deck is None and args.workbook is None:
            raise ValueError("Name at least one template: --deck and/or --workbook")
        if args.action == "use":
            for kind, value in (("deck", args.deck), ("workbook", args.workbook)):
                if value == "":
                    raise ValueError(f"`use` needs a file path after --{kind}")
                if value:
                    print(brand.use(repo, kind, Path(value).expanduser()))
        else:
            for kind, value in (("deck", args.deck), ("workbook", args.workbook)):
                if value is not None:
                    print(brand.reset(repo, kind))
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if (repo.root / ".git").exists():
        print("Save the change: git add -A, then git commit -m \"Update deliverable templates\"")
    return 0


def cmd_add_domain(args: argparse.Namespace) -> int:
    from storylens.scaffold import add_domain, scaffold

    repo = _repo(args.path)
    try:
        slug = add_domain(repo, args.name)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    created = scaffold(Repo.load(repo.root))
    print(f"Added domain `{slug}` to storylens.yaml and created {len(created)} file(s) in knowledge/domains/{slug}/.")
    return 0


def cmd_register_machine(args: argparse.Namespace) -> int:
    from storylens.machine import register_machine

    repo = _repo(args.path)
    for action in register_machine(repo, Path(args.venv) if args.venv else None):
        print(action)
    return 0


def cmd_hash_term(args: argparse.Namespace) -> int:
    from storylens.checks.blocked_terms import term_hash

    term = getpass.getpass("Term to block (input hidden): ")
    if not term.strip():
        print("Nothing entered.", file=sys.stderr)
        return 1
    digest = term_hash(term)
    if args.append:
        with Path(args.append).open("a", encoding="utf-8") as fh:
            fh.write(digest + "\n")
        print(f"Appended hash to {args.append}")
    else:
        print(digest)
    return 0


def cmd_scan_terms(args: argparse.Namespace) -> int:
    from storylens.checks.blocked_terms import HASH_FILE, load_hashes, scan_path
    from storylens.files import repo_files

    root = Path(args.root).resolve()
    hashes = load_hashes(Path(args.hashes))
    if not hashes:
        raise SystemExit(f"No hashes found in {args.hashes}")
    hits = []
    for path in repo_files(root, include_dev=True):
        if path.name != HASH_FILE and path.resolve() != Path(args.hashes).resolve():
            hits += scan_path(root, path, hashes)
    for location, line, digest in hits:
        print(f"FAIL  {location}{':' + str(line) if line else ''}: blocked term (hash {digest}…)")
    print(f"Blocked-term scan: {len(hits)} hit(s).")
    return 1 if hits else 0


def _cell(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def cmd_query(args: argparse.Namespace) -> int:
    import csv
    import time

    from storylens import db

    repo = _repo(args.path)
    sql = sys.stdin.read() if args.sql == "-" else Path(args.sql).read_text(encoding="utf-8-sig")
    out = Path(args.out).resolve() if args.out else None
    if out and not args.allow_outside_dev:
        try:
            inside = out.relative_to(repo.root.resolve()).parts
        except ValueError:
            inside = None
        if inside is not None and inside[0] != "dev":
            print("Error: inside the repo, results go under dev/ (never committed), so data can't be committed "
                  "by accident. Use --allow-outside-dev to override.", file=sys.stderr)
            return 1
    started = time.monotonic()
    try:
        result = db.run(repo, args.connection, sql, max_rows=args.max_rows)
    except db.ReadOnlyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except db.ConnectionSetupError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # the database's own error, reported as-is
        print(f"Query failed on `{args.connection}`: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    seconds = time.monotonic() - started
    more = f" (stopped at --max-rows {args.max_rows}; the result is incomplete)" if result.truncated else ""
    print(f"{len(result.rows):,} row(s), {len(result.columns)} column(s) in {seconds:.1f}s{more}")
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(result.columns)
            writer.writerows([_cell(v) for v in row] for row in result.rows)
        print(f"Saved {out}")
    if args.preview:
        shown = [[_cell(v) for v in row] for row in result.rows[:args.preview]]
        widths = [max(len(str(c)), *(len(r[i]) for r in shown)) if shown else len(str(c))
                  for i, c in enumerate(result.columns)]
        print(" | ".join(str(c).ljust(w) for c, w in zip(result.columns, widths)))
        print("-+-".join("-" * w for w in widths))
        for row in shown:
            print(" | ".join(v.ljust(w) for v, w in zip(row, widths)))
        if len(result.rows) > args.preview:
            print(f"… {len(result.rows) - args.preview:,} more row(s)")
    return 1 if result.truncated and args.fail_on_truncate else 0


def cmd_connect_test(args: argparse.Namespace) -> int:
    from storylens import db

    repo = _repo(args.path)
    names = [args.connection] if args.connection else [str(c.get("name")) for c in repo.config.get("connections") or []
                                                        if isinstance(c, dict)]
    if not names:
        print("No connections in storylens.yaml yet.")
        return 1
    failed = 0
    for name in names:
        try:
            platform = str(db.connection(repo, name).get("platform", ""))
            db.run(repo, name, db.test_sql(platform), max_rows=1)
            print(f"OK    {name}: connected and ran a test query (read-only)")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {name}: {exc}")
    return 1 if failed else 0


def cmd_secrets(args: argparse.Namespace) -> int:
    from storylens import db

    repo = _repo(args.path)
    try:
        conn = db.connection(repo, args.connection)
        if args.action == "clear":
            print("Removed the stored secret." if db.clear_secret(conn) else "No secret was stored.")
            return 0
        user = input(f"Username for {args.connection} (Enter to keep '{db.username(conn) or ''}'): ").strip()
        if user:
            print(f"Saved the username for this computer only: {db.set_username(conn, user)}")
        if str(conn.get("auth", "")).lower() in db.PASSWORD_AUTH:
            value = getpass.getpass(f"Password or token for {args.connection} (hidden; Enter to keep): ")
            if value:
                db.set_secret(conn, value)
                print("Saved in this computer's keychain (never in the repo).")
    except db.ConnectionSetupError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    from storylens import importer

    repo = _repo(args.path)
    source = Path(args.source).expanduser()
    if not source.exists():
        print(f"Error: {source} does not exist", file=sys.stderr)
        return 1
    try:
        if args.kind == "dictionary":
            if not args.connection:
                raise ValueError("dictionary imports need --connection <name from storylens.yaml>")
            report = importer.import_dictionary(repo, source, args.connection, args.database, args.schema,
                                                args.level, args.dry_run)
        elif args.kind == "canonical":
            if not args.domain:
                raise ValueError("canonical imports need --domain <slug>")
            report = importer.import_canonical(repo, source, args.domain, args.dry_run)
        else:
            if not (args.domain and args.into):
                raise ValueError("knowledge imports need --domain <slug> and --into rules|gotchas|metrics|stakeholders")
            report = importer.import_knowledge(repo, source, args.domain, args.into, args.section, args.dry_run)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    for line in report.lines(args.dry_run):
        print(line)
    if not args.dry_run:
        print("Imported files are Draft: review them, then run `storylens validate` and "
              "`storylens validate --only placeholders`.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="storylens", description="StoryLens — from trusted data to executive stories.")
    parser.add_argument("--version", action="version", version=f"storylens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("validate", help="Check the repo against the team standards")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    p.add_argument("--include-dev", action="store_true", help="Also check files under dev/")
    p.add_argument("--only", help="Comma-separated checks to run; `placeholders` (unfilled template text) runs "
                                  "only when named here")
    p.add_argument("--markdown-out", help="Append a markdown report to this file (e.g. a CI summary)")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("doctor", help="Check this machine: Python, virtual environment, drivers, config")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("build", help="Generate each AI tool's agent files from the agent definitions")
    p.add_argument("--check", action="store_true", help="Only report whether generated files are out of date")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("update", help="Bring in the latest StoryLens template, keeping the team's content")
    p.add_argument("--template", help="New template location (folder or Git URL), e.g. after the template moves to Git")
    p.add_argument("--change-answers", action="store_true", help="Ask the setup questions again (current answers are the defaults)")
    p.add_argument("--vcs-ref", help="Template version to use (Git tag or branch), when the template is in Git")
    p.add_argument("--yes", action="store_true", help="Don't ask for confirmation when the folder is not tracked by Git")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("post-update", help="Steps run by `storylens update` after template files change")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_post_update)

    p = sub.add_parser("brand", help="Show, replace or reset the team's PowerPoint and Excel templates (brand/)")
    p.add_argument("action", choices=["status", "use", "reset", "layouts"],
                   help="status: what's in use; use: copy your own template in; reset: back to the neutral template; "
                        "layouts: map StoryLens slide layouts to the names in your deck template")
    p.add_argument("--deck", nargs="?", const="", help="use: path to a .potx/.pptx file; reset: no value needed")
    p.add_argument("--workbook", nargs="?", const="", help="use: path to a .xlsx/.xltx file; reset: no value needed")
    p.add_argument("--write", action="store_true", help="layouts: save the suggested mapping in brand/theme.yaml")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_brand)

    p = sub.add_parser("scaffold", help="Create folders and files for domains listed in storylens.yaml")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_scaffold)

    p = sub.add_parser("add-domain", help="Add a domain to storylens.yaml and scaffold it")
    p.add_argument("name", help='Domain name, e.g. "Customer Success"')
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_add_domain)

    p = sub.add_parser("register-machine",
                       help="Record this machine's virtual environment; set up personal preferences (incl. for Copilot)")
    p.add_argument("--venv", help="Path to the virtual environment used for this repo (default: keep the recorded one)")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_register_machine)

    p = sub.add_parser("hash-term", help="Hash a term for blocked-terms.sha256 (input is hidden)")
    p.add_argument("--append", help="Append the hash to this file")
    p.set_defaults(func=cmd_hash_term)

    p = sub.add_parser("scan-terms", help="Scan a folder for blocked terms (including inside Office files)")
    p.add_argument("--hashes", required=True, help="File with one SHA-256 hash per line")
    p.add_argument("root", nargs="?", default=".", help="Folder to scan (default: current folder)")
    p.set_defaults(func=cmd_scan_terms)

    p = sub.add_parser("query", help="Run read-only SQL on a connection; save the result as CSV under dev/")
    p.add_argument("connection", help="Connection name from storylens.yaml")
    p.add_argument("sql", help="Path to a .sql file, or - to read from standard input")
    p.add_argument("--out", help="CSV file to write (inside the repo it must be under dev/)")
    p.add_argument("--max-rows", type=int, default=100_000, help="Stop after this many rows (default 100000)")
    p.add_argument("--preview", type=int, default=10, help="Rows to print (default 10; 0 for none)")
    p.add_argument("--fail-on-truncate", action="store_true", help="Exit with an error when --max-rows was reached")
    p.add_argument("--allow-outside-dev", action="store_true", help="Allow --out inside the repo but outside dev/")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_query)

    p = sub.add_parser("connect-test", help="Check that each connection (or one) opens and runs a read-only test query")
    p.add_argument("connection", nargs="?", help="Connection name (default: all)")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_connect_test)

    p = sub.add_parser("secrets", help="Store this computer's username and password/token for a connection")
    p.add_argument("action", choices=["set", "clear"])
    p.add_argument("connection", help="Connection name from storylens.yaml")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_secrets)

    p = sub.add_parser("import", help="Bring existing docs into StoryLens format (Draft): dictionaries, canonical "
                                      "queries, knowledge sections")
    p.add_argument("kind", choices=["dictionary", "canonical", "knowledge"])
    p.add_argument("source", help="Markdown file (or a folder of canonical-query files)")
    p.add_argument("--connection", help="dictionary: connection the tables live on")
    p.add_argument("--database", help="dictionary: database for table names without one")
    p.add_argument("--schema", help="dictionary: schema for table names without one (default dbo)")
    p.add_argument("--level", type=int, default=2, help="dictionary: heading level of one table (default 2: ##)")
    p.add_argument("--domain", help="canonical/knowledge: domain slug")
    p.add_argument("--into", choices=["rules", "gotchas", "metrics", "stakeholders"], help="knowledge: target file")
    p.add_argument("--section", help="knowledge: import only the section whose heading contains this text")
    p.add_argument("--dry-run", action="store_true", help="Show what would be written, write nothing")
    p.add_argument("--path", help="Repo folder (default: current folder)")
    p.set_defaults(func=cmd_import)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows consoles often use a legacy code page: replace characters it can't show instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    return args.func(args)
