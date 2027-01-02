"""Fast, strictly read-only static pre-scanner for deep audit leads."""

from __future__ import annotations

import os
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
    ".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm",
    ".sqlite-wal", ".sqlite-shm", ".sqlite3-wal", ".sqlite3-shm",
    ".pyc", ".pyo", ".lock", ".map",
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


def prescan_repository(
    target_dir: Path,
    max_leads: int = 50,
    extra_dirs: list[Path] | None = None,
) -> dict[str, Any]:
    """Scan non-markdown source files read-only (with pruned os.walk) and emit static audit leads."""
    root = target_dir.resolve()
    if not root.is_dir():
        return {
            "total_files": 0,
            "truncated": False,
            "languages": {},
            "summary_counts": {k: 0 for k, _, _ in _LEAD_PATTERNS},
            "leads": [],
        }

    scan_roots: list[tuple[Path, str | None]] = [(root, None)]
    for raw_extra in extra_dirs or []:
        try:
            extra_resolved = raw_extra.resolve()
        except OSError:
            continue
        if extra_resolved.is_dir() and not extra_resolved.is_relative_to(root):
            scan_roots.append((extra_resolved, extra_resolved.name))

    ext_counts: Counter[str] = Counter()
    summary_counts: Counter[str] = Counter({k: 0 for k, _, _ in _LEAD_PATTERNS})
    leads: list[dict[str, Any]] = []
    seen_files: set[Path] = set()
    total_files = 0
    truncated = False

    for base_root, prefix in scan_roots:
        if truncated:
            break
        for dirpath, dirnames, filenames in os.walk(base_root):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            cur = Path(dirpath)
            for fname in sorted(filenames):
                entry = cur / fname
                try:
                    resolved = entry.resolve()
                    rel_path = resolved.relative_to(base_root)
                except (OSError, ValueError):
                    continue
                if resolved in seen_files:
                    continue
                seen_files.add(resolved)
                suffix = resolved.suffix.lower()
                if (
                    suffix in EXCLUDED_EXTENSIONS
                    or suffix in _BINARY_EXTS
                    or suffix in _EXCLUDED_DATA_EXTS
                ):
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
                    if resolved.stat().st_size > MAX_FILE_BYTES:
                        continue
                    content = resolved.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue

                rel_str = (
                    f"{prefix}/{rel_path.as_posix()}" if prefix else rel_path.as_posix()
                )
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
            if truncated:
                break

    top_languages = dict(ext_counts.most_common(10))
    return {
        "total_files": total_files,
        "truncated": truncated,
        "languages": top_languages,
        "summary_counts": dict(summary_counts),
        "leads": leads,
    }
