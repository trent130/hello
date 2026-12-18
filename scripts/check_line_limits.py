#!/usr/bin/env python3
"""Enforce the repository line limits.

Two guards live here, both stdlib-only and cross-platform:

* **File size** (default mode, or ``--all``): a tracked code file may not
  exceed 500 lines. Pre-commit passes the staged filenames; ``--all`` audits
  every file reported by ``git ls-files``.
* **Diff size** (``--diff``): the staged diff may not exceed 1000 changed
  lines (additions + deletions), as reported by ``git diff --cached --numstat``.

Scope (file-size mode): ``.py .ts .tsx .js .jsx .mjs .cjs .css .sh``.

Excluded paths (never guarded, because they are generated, vendored or
data-ish rather than hand-written code):

* Django migrations (``*/migrations/*``)
* generated API types (``frontend/app/type/generated/*``)
* dependencies and build output: ``node_modules``, ``.venv``, ``staticfiles``,
  ``media``, ``.next``
* vendored/third-party code: ``vendor/``, ``third_party/``
* snapshots: ``__snapshots__/`` directories and ``*.snap`` files
* minified assets: ``*.min.js``, ``*.min.css``
* lockfiles (``package-lock.json``, ``yarn.lock``, ``pnpm-lock.yaml``,
  ``poetry.lock``, ``Pipfile.lock``, ``uv.lock``, ...)

Grandfathering: a file that is already over the cap at ``HEAD`` may be touched
only if it shrinks (staged line count <= line count at ``HEAD``). New or
growing files over the cap are blocked; deletions always pass. ``--all`` is
the strict audit and does not grandfather anything.

Bypasses:

* ``LINE_GUARD_ALLOW_LARGE_DIFF=1`` for an intentional bulk diff.
* ``SKIP=<hook-id> git commit ...`` to skip a pre-commit hook.
* ``git commit --no-verify`` to skip every hook (use sparingly).

Exit codes: 0 when everything passes, 1 on a violation, 2 on a git/usage error.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import PurePosixPath

MAX_FILE_LINES = 500
MAX_DIFF_LINES = 1000
DIFF_BYPASS_ENV = "LINE_GUARD_ALLOW_LARGE_DIFF"

CODE_EXTENSIONS = frozenset({".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".css", ".sh"})
EXCLUDED_DIRECTORY_NAMES = frozenset(
    {
        "node_modules",
        ".venv",
        "staticfiles",
        "media",
        ".next",
        "__snapshots__",
        "vendor",
        "third_party",
    }
)
EXCLUDED_PATH_PREFIXES = ("frontend/app/type/generated/",)
EXCLUDED_FILE_NAMES = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "Pipfile.lock",
        "uv.lock",
        "composer.lock",
        "Gemfile.lock",
        "Cargo.lock",
    }
)
EXCLUDED_SUFFIXES = (".snap", ".min.js", ".min.css")


def _posix(path: str) -> str:
    """Normalize a path to a repo-relative POSIX string."""
    normalized = path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def is_excluded(path: str) -> bool:
    """Return True when *path* is generated, vendored or otherwise exempt."""
    normalized = _posix(path)
    pure = PurePosixPath(normalized)
    if any(part in EXCLUDED_DIRECTORY_NAMES for part in pure.parts):
        return True
    if "migrations" in pure.parts:
        return True
    if normalized.startswith(EXCLUDED_PATH_PREFIXES):
        return True
    if pure.name in EXCLUDED_FILE_NAMES:
        return True
    return normalized.endswith(EXCLUDED_SUFFIXES)


def is_guarded_code(path: str) -> bool:
    """Return True when *path* is in scope and not excluded."""
    pure = PurePosixPath(_posix(path))
    return pure.suffix in CODE_EXTENSIONS and not is_excluded(path)


def _git(*args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", *args],
        capture_output=True,
        check=False,
    )


def _git_text(*args: str) -> str:
    result = _git(*args)
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {message}")
    return result.stdout.decode("utf-8", "surrogateescape")


def count_lines(data: bytes) -> int:
    """Count physical lines, including a final line without a newline."""
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


def _read_index(path: str) -> bytes | None:
    result = _git("show", f":{path}")
    if result.returncode != 0:
        return None
    return result.stdout


def _read_head(path: str) -> bytes | None:
    result = _git("show", f"HEAD:{path}")
    if result.returncode != 0:
        return None
    return result.stdout


def _read_worktree(path: str) -> bytes | None:
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None


def _staged_paths() -> list[str]:
    output = _git_text("diff", "--cached", "--name-only", "--diff-filter=ACMR")
    return [line for line in output.splitlines() if line]


def _tracked_paths() -> list[str]:
    output = _git("ls-files", "-z")
    if output.returncode != 0:
        raise RuntimeError(
            "git ls-files failed: " + output.stderr.decode("utf-8", "replace").strip()
        )
    return [path for path in output.stdout.decode("utf-8", "surrogateescape").split("\0") if path]


def _file_violation(path: str, lines: int, head_lines: int | None, strict: bool) -> str | None:
    if lines <= MAX_FILE_LINES:
        return None
    if strict:
        return f"{path}: {lines} lines (limit {MAX_FILE_LINES})"
    if head_lines is not None and lines <= head_lines:
        # Grandfathered: the file was already over the cap and did not grow.
        return None
    if head_lines is None:
        return f"{path}: {lines} lines (new file, limit {MAX_FILE_LINES})"
    return (
        f"{path}: {lines} lines (was {head_lines} at HEAD, "
        f"limit {MAX_FILE_LINES}) - it may only shrink"
    )


def check_file_sizes(paths: list[str], strict: bool) -> int:
    violations = []
    for path in sorted(set(paths)):
        if not is_guarded_code(path):
            continue
        if strict:
            content = _read_worktree(path)
            head_lines = None
        else:
            content = _read_index(path)
            if content is None:
                content = _read_worktree(path)
            head_lines = _read_head(path)
            if head_lines is not None:
                head_lines = count_lines(head_lines)
        if content is None:
            # Deleted or unreadable file: deletions always pass.
            continue
        violation = _file_violation(path, count_lines(content), head_lines, strict)
        if violation:
            violations.append(violation)

    if not violations:
        return 0
    print("Line limit exceeded:", file=sys.stderr)
    for violation in violations:
        print(f"  {violation}", file=sys.stderr)
    print(
        "\nSplit the file into a package directory (see docs/line-limits.md) "
        "or shrink it below the cap.",
        file=sys.stderr,
    )
    return 1


def check_diff_size() -> int:
    try:
        output = _git_text("diff", "--cached", "--numstat")
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    total = 0
    per_file: dict[str, int] = {}
    for line in output.splitlines():
        fields = line.split("\t", 2)
        if len(fields) != 3:
            continue
        added, deleted, path = fields
        if added == "-" or deleted == "-":
            continue  # binary file
        if is_excluded(path):
            continue
        changed = int(added) + int(deleted)
        total += changed
        per_file[path] = changed

    if total <= MAX_DIFF_LINES:
        return 0

    print(
        f"Commit diff is {total} changed lines (limit {MAX_DIFF_LINES}):",
        file=sys.stderr,
    )
    for path, changed in sorted(per_file.items(), key=lambda item: item[1], reverse=True)[:10]:
        print(f"  {changed:>6}  {path}", file=sys.stderr)
    if os.environ.get(DIFF_BYPASS_ENV) == "1":
        print(f"\n{DIFF_BYPASS_ENV}=1: allowing the large diff.", file=sys.stderr)
        return 0
    print(
        "\nSplit the change into smaller commits. For an intentional bulk change "
        f"set {DIFF_BYPASS_ENV}=1, or skip the hook with SKIP=line-limit-diff-size "
        "or git commit --no-verify (see docs/line-limits.md).",
        file=sys.stderr,
    )
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Enforce the repository line limits (see docs/line-limits.md)."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--all",
        action="store_true",
        help="audit every tracked file (strict: no grandfathering)",
    )
    mode.add_argument(
        "--diff",
        action="store_true",
        help="check the staged diff size instead of file sizes",
    )
    parser.add_argument("paths", nargs="*", help="files to check (pre-commit passes these)")
    args = parser.parse_args(argv)

    try:
        if args.diff:
            return check_diff_size()
        if args.all:
            return check_file_sizes(_tracked_paths(), strict=True)
        paths = args.paths or _staged_paths()
        return check_file_sizes(paths, strict=False)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
