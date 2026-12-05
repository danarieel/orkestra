"""Mask sensitive text and scan staged Git changes without printing matched values."""

from __future__ import annotations

import argparse
import ipaddress
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Finding:
    """A redacted finding that never contains the matched value."""

    category: str
    line_number: int


PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private key",
        re.compile(
            (
                r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?"
                r"-----END [A-Z0-9 ]*PRIVATE KEY-----"
            ),
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        "authorization token",
        re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE),
    ),
    (
        "GitHub token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    ),
    (
        "cloud access key",
        re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    ),
    (
        "API token",
        re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    ),
    (
        "Slack token",
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    ),
    (
        "JWT",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    ),
    (
        "email address",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "phone number",
        re.compile(
            r"(?<!\w)(?:\+\d{1,3}[ \t.-]?)?"
            r"(?:\(?\d{2,4}\)?[ \t.-]?){2,4}\d{2,4}(?!\w)"
        ),
    ),
    (
        "IPv4 address",
        re.compile(
            r"(?<![\d.])(?:25[0-5]|2[0-4]\d|1?\d?\d)"
            r"(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![\d.])"
        ),
    ),
)

SENSITIVE_ASSIGNMENT = re.compile(
    r"""(?ix)
    \b(?:[A-Z0-9_]*)(password|passwd|secret|api[_-]?key|access[_-]?token|
       refresh[_-]?token|client[_-]?secret|encryption[_-]?key)
    \b["']?(\s*[:=]\s*)["']?([^\s,;"']{4,})
    """
)

DOCUMENTATION_NETWORKS = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)
PUBLIC_DNS_ADDRESSES = {"8.8.8.8", "1.1.1.1", "9.9.9.9"}
HISTORICAL_PII_WARNINGS = {
    "README.md": {"secret assignment": frozenset({103, 109, 273})},
    "docs/readme-ru.md": {"secret assignment": frozenset({103})},
    "workflows/all.json": {
        "email address": frozenset(
            {236, 527, 530, 824, 1511, 1805, 1980, 2053, 2102}
        )
    },
    "workflows/create-run.json": {"email address": frozenset({27})},
    "workflows/error-handler.json": {"email address": frozenset({197})},
    "workflows/watchdog.json": {"email address": frozenset({82})},
    "workflows/reviewer-v0.json": {"email address": frozenset({280})},
    "workflows/analyst-v0.json": {"email address": frozenset({256})},
    "workflows/dispatcher-v0.json": {"email address": frozenset({272})},
    "workflows/pipeline-v0.json": {"email address": frozenset({1527})},
    "workflows/smoke-test.json": {"email address": frozenset({231})},
    "tests/test_pii_mask.py": {"email address": frozenset({83})},
    "tests/check-secrets-test.sh": {
        "secret assignment": frozenset({20}),
        "email address": frozenset({39}),
    },
}

FORBIDDEN_PATH_PARTS = ("backups/", "data/", "private/")
FORBIDDEN_SUFFIXES = (
    ".dump", ".sql.gz", ".sqlite", ".sqlite3", ".db", ".pem", ".key",
    ".p12", ".pfx", ".ppk", ".tar", ".tar.gz", ".zip", ".bak", ".backup",
)


def mask_sensitive_text(value: str) -> str:
    """Replace common secrets and personal identifiers with stable labels."""
    masked = SENSITIVE_ASSIGNMENT.sub(
        lambda match: (
            match.group(0)
            if match.group(3).startswith(("CHANGE_ME", "$"))
            else f"{match.group(1)}{match.group(2)}[REDACTED_SECRET]"
        ),
        value,
    )
    for category, pattern in PATTERNS:
        label = category.upper().replace(" ", "_")
        if category == "phone number":
            def replace_phone(match: re.Match[str]) -> str:
                digits = re.sub(r"\D", "", match.group(0))
                return (
                    "[REDACTED_PHONE_NUMBER]"
                    if 9 <= len(digits) <= 15
                    else match.group(0)
                )

            masked = pattern.sub(replace_phone, masked)
        else:
            masked = pattern.sub(f"[REDACTED_{label}]", masked)
    return masked


def scan_text(
    value: str, ignored_categories: frozenset[str] = frozenset()
) -> list[Finding]:
    """Return categories and line numbers only; never return matched values."""
    findings: list[Finding] = []
    for category, pattern in PATTERNS:
        if category in ignored_categories:
            continue
        for match in pattern.finditer(value):
            if category == "email address":
                email = match.group(0).lower()
                if email in {
                    "git@github.com",
                    "git@gitlab.com",
                    "git@bitbucket.org",
                } or email.endswith(
                    ("@users.noreply.github.com", "@example.test", "@example.com", "@example.org", "@example.net")
                ):
                    continue
            if category == "IPv4 address":
                address = ipaddress.ip_address(match.group(0))
                if (
                    match.group(0) in PUBLIC_DNS_ADDRESSES
                    or address.is_loopback
                    or address.is_unspecified
                    or any(address in network for network in DOCUMENTATION_NETWORKS)
                ):
                    continue
            if category == "phone number":
                digits = re.sub(r"\D", "", match.group(0))
                if not 9 <= len(digits) <= 15:
                    continue
                if not re.search(r"[+() \t.-]", match.group(0)):
                    context = value[max(0, match.start() - 24):match.start()]
                    if not re.search(
                        r"\b(?:phone|mobile|tel|telephone)\s*[:=]\s*$",
                        context,
                        re.IGNORECASE,
                    ):
                        continue
            line_number = value.count("\n", 0, match.start()) + 1
            findings.append(Finding(category, line_number))

    for match in SENSITIVE_ASSIGNMENT.finditer(value):
        secret_value = match.group(3).strip()
        if secret_value.startswith(("CHANGE_ME", "synthetic-", "SYNTHETIC", "$")):
            continue
        line_number = value.count("\n", 0, match.start()) + 1
        findings.append(Finding("secret assignment", line_number))

    return sorted(findings, key=lambda finding: (finding.line_number, finding.category))


def _added_lines(diff: str) -> Iterable[tuple[str, int, str]]:
    """Yield added source lines with their staged file path and hunk line number."""
    path = ""
    new_line = 0
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("@@"):
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if match:
                new_line = int(match.group(1)) - 1
        elif line.startswith("+") and not line.startswith("+++"):
            new_line += 1
            yield path, new_line, line[1:]
        elif line.startswith(" "):
            new_line += 1


def _staged_diff() -> str:
    """Read staged changes from Git without invoking a shell."""
    result = subprocess.run(
        ["git", "diff", "--cached", "--unified=0", "--no-ext-diff", "--no-color"],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError("Unable to read staged Git changes")
    return result.stdout


def _environment_secrets() -> list[str]:
    """Read only secret-like values from .env; never print them."""
    env_path = Path(".env")
    if not env_path.is_file():
        return []

    values: list[str] = []
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        if not re.search(
            r"(PASSWORD|TOKEN|SECRET|API_KEY|PRIVATE_KEY|CREDENTIAL|ENCRYPTION_KEY)",
            key,
            re.IGNORECASE,
        ):
            continue
        value = value.strip().strip("\"'")
        if len(value) >= 8 and not value.startswith("CHANGE_ME"):
            values.append(value)
    return values


def _is_forbidden_path(path: str) -> bool:
    """Identify local secret and data artifacts by path."""
    normalized = path.replace("\\", "/")
    path_parts = normalized.split("/")
    contains_environment_file = any(
        part in {".env", ".envrc", ".secrets"}
        or (part.startswith(".env.") and part != ".env.example")
        for part in path_parts
    )
    filename = path_parts[-1].lower()
    contains_log_file = filename.endswith(".log") or bool(
        re.search(r"\.log\.\d+(?:\.gz)?$", filename)
    )
    return (
        contains_environment_file
        or contains_log_file
        or any(part in normalized for part in FORBIDDEN_PATH_PARTS)
        or normalized.endswith(FORBIDDEN_SUFFIXES)
        or (
            normalized.endswith(".sql")
            and not normalized.startswith("db/")
            and filename != "01-schema.sql"
        )
    )


def _forbidden_paths(
    diff: str, changed_paths: Iterable[str] = ()
) -> set[str]:
    """Find forbidden paths, including binary files without unified diff headers."""
    paths = set(changed_paths)
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            paths.add(line[6:])
    return {path for path in paths if _is_forbidden_path(path)}


def _git_changed_paths(command: list[str]) -> list[str]:
    """Read changed Git paths as NUL-delimited names, including binary files."""
    result = subprocess.run(
        command,
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError("Unable to read changed Git paths")
    return [
        path.decode("utf-8", errors="surrogateescape")
        for path in result.stdout.split(b"\0")
        if path
    ]


def _is_historical_warning(path: str, category: str, line_number: int) -> bool:
    """Match only documented legacy findings at their original path and line."""
    allowed_lines = HISTORICAL_PII_WARNINGS.get(path, {}).get(category, frozenset())
    return line_number in allowed_lines


def _check_diff(
    diff: str,
    scope: str,
    include_environment: bool,
    changed_paths: Iterable[str] = (),
) -> int:
    """Scan a Git patch while emitting only redacted finding metadata."""
    if not diff:
        print(f"No {scope} changes.")
        return 0

    failures = 0
    forbidden_paths = _forbidden_paths(diff, changed_paths)

    for path in sorted(forbidden_paths):
        print(f"FAIL: prohibited local-data file in {scope}: {path}")
        failures += 1

    environment_secrets = _environment_secrets() if include_environment else []
    for path, line_number, content in _added_lines(diff):
        if path in forbidden_paths:
            continue
        ignored = set()
        lowered_path = str(path).lower()
        if lowered_path.endswith(
            (".json", ".js", ".py", ".sh", ".yml", ".yaml")
        ) or lowered_path.lstrip("_").startswith("tests/thinking/"):
            ignored.add("phone number")
        if path in {"LICENSE", ".env.example"}:
            ignored.add("email address")
        for finding in scan_text(content, ignored_categories=frozenset(ignored)):
            if (
                scope == "Git history"
                and _is_historical_warning(path, finding.category, line_number)
            ):
                print(
                    f"WARN: known legacy {finding.category} finding in {path}; "
                    "current-tree checks remain enforced"
                )
                continue
            print(f"FAIL: {finding.category} detected in {scope} {path}:{line_number}")
            failures += 1
        for secret in environment_secrets:
            if secret in content:
                print(f"FAIL: value from .env detected in {scope} {path}:{line_number}")
                failures += 1

    if failures:
        print(
            f"Security scan failed with {failures} finding(s). "
            "Values were not printed."
        )
        return 1
    print(f"Security scan passed ({scope}).")
    return 0


def check_staged_changes() -> int:
    """Reject secrets, PII, and local-data files in staged additions."""
    paths = _git_changed_paths(
        ["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT"]
    )
    return _check_diff(
        _staged_diff(), "staged", include_environment=True, changed_paths=paths
    )


def check_git_history() -> int:
    """Scan all reachable Git history for previously committed secrets and PII."""
    result = subprocess.run(
        [
            "git",
            "log",
            "--all",
            "-p",
            "--pretty=format:",
            "--unified=0",
            "--no-ext-diff",
            "--no-color",
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError("Unable to read Git history")
    paths = _git_changed_paths(
        ["git", "log", "--all", "--name-only", "--format=", "-z"]
    )
    return _check_diff(
        result.stdout, "Git history", include_environment=False, changed_paths=paths
    )


def check_files(paths: list[str]) -> int:
    """Scan exported text files, reporting paths and categories only."""
    failures = 0
    for raw_path in paths:
        path = Path(raw_path)
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            print(f"FAIL: cannot read text file: {path}")
            failures += 1
            continue
        ignored = (
            frozenset({"phone number"})
            if str(path).lower().endswith(
                (".json", ".js", ".py", ".sh", ".yml", ".yaml")
            )
            else frozenset()
        )
        for finding in scan_text(content, ignored_categories=ignored):
            print(f"FAIL: {finding.category} detected in {path}:{finding.line_number}")
            failures += 1
        for secret in _environment_secrets():
            if secret in content:
                print(f"FAIL: value from .env detected in {path}")
                failures += 1
    if failures:
        print(
            f"Security scan failed with {failures} finding(s). "
            "Values were not printed."
        )
        return 1
    print("Security scan passed.")
    return 0


def main() -> int:
    """Run staged-change scanning or mask text received on stdin."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-staged", action="store_true")
    parser.add_argument("--check-history", action="store_true")
    parser.add_argument("--check-files", nargs="*")
    args = parser.parse_args()

    if args.check_staged:
        return check_staged_changes()
    if args.check_history:
        return check_git_history()
    if args.check_files is not None:
        return check_files(args.check_files)
    sys.stdout.write(mask_sensitive_text(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
