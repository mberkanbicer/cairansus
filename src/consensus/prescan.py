"""Fast, strictly read-only static pre-scanner for deep audit leads."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

from consensus.mcp_readonly import EXCLUDED_EXTENSIONS, IGNORED_DIRS

MAX_SCANNED_FILES = 2000
MAX_FILE_BYTES = 512 * 1024

_BINARY_EXTS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".exe", ".dll", ".so", ".dylib",
    ".db", ".sqlite", ".sqlite3", ".pyc", ".pyo", ".lock", ".map",
})

_EXCLUDED_DATA_EXTS = frozenset({".log", ".jsonl", ".ndjson", ".csv", ".tsv"})

_NO_LEAD_SCAN_EXTS = frozenset({
    ".json", ".txt", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg",
})

_UI_PLACEHOLDER_ATTR_RE = re.compile(r"\bplaceholder\s*=\s*(?:['\"{])", re.IGNORECASE)

_LEAD_PATTERNS: list[tuple[str, re.Pattern[str], bool]] = [
    # (kind, compiled regex, skip_test_files)
    ("todo_fixme", re.compile(r"\b(?:TODO|FIXME|HACK|XXX)\b"), False),
    (
        "placeholder_mock",
        re.compile(
            r"(?:(?<![a-zA-Z])(?:placeholder|dummy|mock_data|fake_[a-zA-Z0-9_]+|stub|hardcoded)(?![a-zA-Z])|\blorem\s+ipsum\b)",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "not_implemented",
        re.compile(
            r"(?:\bNotImplementedError\b|\braise\s+NotImplemented\b|throw\s+new\s+Error\s*\(\s*['\"]not\s+implemented|\bunimplemented!\s*\(|\btodo!\s*\()",
            re.IGNORECASE,
        ),
        False,
    ),
    (
        "empty_error_handler",
        re.compile(
            r"(?:except\b[^:\n]*:\s*pass\b|catch\s*\([^)]*\)\s*\{\s*\})"
        ),
        False,
    ),
]


def _is_test_file(rel_path: str) -> bool:
    name = Path(rel_path).name.lower()
    parts = [p.lower() for p in Path(rel_path).parts]
    if "tests" in parts or "__tests__" in parts or "fixtures" in parts:
        return True
    if name.startswith("test_") or ".test." in name or ".spec." in name or name.endswith("_test.go"):
        return True
    return False


def prescan_repository(target_dir: Path, max_leads: int = 50) -> dict[str, Any]:
    """Scan non-markdown source files read-only and emit objective static audit leads."""
    root = target_dir.resolve()
    if not root.is_dir():
        return {
            "total_files": 0,
            "truncated": False,
            "languages": {},
            "summary_counts": {k: 0 for k, _, _ in _LEAD_PATTERNS},
            "leads": [],
        }

    ext_counts: Counter[str] = Counter()
    summary_counts: Counter[str] = Counter({k: 0 for k, _, _ in _LEAD_PATTERNS})
    leads: list[dict[str, Any]] = []
    total_files = 0
    truncated = False

    for entry in sorted(root.rglob("*")):
        if not entry.is_file():
            continue
        try:
            rel_path = entry.resolve().relative_to(root)
        except ValueError:
            continue
        if any(part in IGNORED_DIRS for part in rel_path.parts):
            continue
        suffix = entry.suffix.lower()
        if suffix in EXCLUDED_EXTENSIONS or suffix in _BINARY_EXTS or suffix in _EXCLUDED_DATA_EXTS:
            continue

        total_files += 1
        if total_files > MAX_SCANNED_FILES:
            truncated = True
            total_files = MAX_SCANNED_FILES
            break

        ext_counts[suffix or "(no-ext)"] += 1

        if suffix in _NO_LEAD_SCAN_EXTS:
            continue

        try:
            if entry.stat().st_size > MAX_FILE_BYTES:
                continue
            content = entry.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        rel_str = rel_path.as_posix()
        is_test = _is_test_file(rel_str)
        lines = content.splitlines()
        for lineno, line in enumerate(lines, start=1):
            for kind, pattern, skip_tests in _LEAD_PATTERNS:
                if skip_tests and is_test:
                    continue
                if kind == "placeholder_mock" and _UI_PLACEHOLDER_ATTR_RE.search(line):
                    continue
                if pattern.search(line):
                    summary_counts[kind] += 1
                    if len(leads) < max_leads:
                        leads.append({
                            "kind": kind,
                            "file_path": rel_str,
                            "line": lineno,
                            "snippet": line.strip()[:140],
                        })
                    break

    top_languages = dict(ext_counts.most_common(10))
    return {
        "total_files": total_files,
        "truncated": truncated,
        "languages": top_languages,
        "summary_counts": dict(summary_counts),
        "leads": leads,
    }
