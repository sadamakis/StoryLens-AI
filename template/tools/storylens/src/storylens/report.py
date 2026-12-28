from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class Finding:
    level: str
    check: str
    path: str
    message: str
    line: int | None = None

    @property
    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path


def error(check: str, path: str, message: str, line: int | None = None) -> Finding:
    return Finding(ERROR, check, path, message, line)


def warning(check: str, path: str, message: str, line: int | None = None) -> Finding:
    return Finding(WARNING, check, path, message, line)


def _sorted(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (f.level != ERROR, f.check, f.path, f.line or 0))


def render_text(findings: list[Finding], files_checked: int) -> str:
    lines = []
    for f in _sorted(findings):
        marker = "FAIL" if f.level == ERROR else "WARN"
        lines.append(f"{marker}  [{f.check}] {f.location}: {f.message}")
    counts = Counter(f.level for f in findings)
    verdict = "PASSED" if counts[ERROR] == 0 else "FAILED"
    lines.append(f"\nStoryLens validate {verdict}: {files_checked} files checked, "
                 f"{counts[ERROR]} error(s), {counts[WARNING]} warning(s).")
    return "\n".join(lines)


def render_markdown(findings: list[Finding], files_checked: int) -> str:
    counts = Counter(f.level for f in findings)
    verdict = "✅ Passed" if counts[ERROR] == 0 else "❌ Needs fixes"
    out = [
        "## StoryLens validation",
        "",
        f"**Verdict:** {verdict} · {files_checked} files checked · "
        f"{counts[ERROR]} error(s) · {counts[WARNING]} warning(s)",
        "",
    ]
    if findings:
        out += ["| | Check | Location | Message |", "|---|---|---|---|"]
        for f in _sorted(findings):
            icon = "❌" if f.level == ERROR else "⚠️"
            message = f.message.replace("|", "\\|")
            out.append(f"| {icon} | {f.check} | `{f.location}` | {message} |")
    return "\n".join(out) + "\n"
