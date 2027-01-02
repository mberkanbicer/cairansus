"""Read-only git status/diff inspection and previous-session report comparison."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from consensus.mcp_readonly import EXCLUDED_EXTENSIONS

_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]{3,}")
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "when", "missing",
    "error", "issue", "bug", "risk", "file", "code", "not", "are", "was", "has",
    "bir", "ile", "için", "olan", "veya", "gibi", "daha", "çok", "yok", "var",
})


def get_git_diff_summary(target_dir: Path) -> dict[str, Any]:
    """Return read-only git branch and non-markdown modified/untracked file counts."""
    root = target_dir.resolve()
    empty = {
        "is_git_repo": False,
        "branch": None,
        "changed_files": [],
        "total_changed": 0,
    }
    if not root.is_dir():
        return empty

    try:
        branch_proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if branch_proc.returncode != 0:
            return empty
        branch = branch_proc.stdout.strip() or None

        status_proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", "status", "--porcelain"],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if status_proc.returncode != 0:
            return {"is_git_repo": True, "branch": branch, "changed_files": [], "total_changed": 0}
    except (OSError, subprocess.SubprocessError):
        return empty

    changed: list[dict[str, str]] = []
    for line in status_proc.stdout.splitlines():
        if len(line) < 4:
            continue
        code = line[:2].strip() or "?"
        path_part = line[3:].strip()
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1].strip()
        if len(path_part) >= 2 and path_part.startswith('"') and path_part.endswith('"'):
            path_part = path_part[1:-1]
        if Path(path_part).suffix.lower() in EXCLUDED_EXTENSIONS:
            continue
        changed.append({"status": code, "path": path_part.replace("\\", "/")})

    return {
        "is_git_repo": True,
        "branch": branch,
        "changed_files": changed[:100],
        "total_changed": len(changed),
    }


def _primary_file(finding: dict[str, Any]) -> str:
    ev = finding.get("evidence") or []
    if ev and isinstance(ev[0], dict):
        return str(ev[0].get("file_path") or "").replace("\\", "/").lower().strip()
    return ""


def _title_tokens(finding: dict[str, Any]) -> set[str]:
    text = str(finding.get("title") or "").lower()
    return {t for t in _TOKEN_RE.findall(text) if t not in _STOPWORDS}


def _findings_match(a: dict[str, Any], b: dict[str, Any]) -> bool:
    ta = str(a.get("title") or "").strip().lower()
    tb = str(b.get("title") or "").strip().lower()
    if ta and tb and ta == tb:
        return True
    fa = _primary_file(a)
    fb = _primary_file(b)
    if not fa or fa != fb:
        return False
    toks_a = _title_tokens(a)
    toks_b = _title_tokens(b)
    if not toks_a or not toks_b:
        return False
    inter = len(toks_a & toks_b)
    union = len(toks_a | toks_b)
    return union > 0 and (inter / union) >= 0.45


def _compact_finding(f: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(f.get("id") or ""),
        "title": str(f.get("title") or ""),
        "severity": str(f.get("severity") or ""),
        "category": str(f.get("category") or ""),
        "file_path": _primary_file(f),
    }


def compare_analysis_reports(
    current_payload: dict[str, Any],
    previous_payload: dict[str, Any],
) -> dict[str, Any]:
    """Compare two ConsensusReport payloads into resolved, persisting, and new findings."""
    current = list(current_payload.get("agreed_findings") or [])
    previous = list(previous_payload.get("agreed_findings") or [])

    matched_prev: set[int] = set()
    persisting: list[dict[str, Any]] = []
    new: list[dict[str, Any]] = []

    for cur in current:
        match_idx = next(
            (i for i, prev in enumerate(previous) if i not in matched_prev and _findings_match(cur, prev)),
            None,
        )
        if match_idx is not None:
            matched_prev.add(match_idx)
            persisting.append(_compact_finding(cur))
        else:
            new.append(_compact_finding(cur))

    resolved = [
        _compact_finding(prev)
        for i, prev in enumerate(previous)
        if i not in matched_prev
    ]

    return {
        "resolved": resolved,
        "persisting": persisting,
        "new": new,
        "counts": {
            "resolved": len(resolved),
            "persisting": len(persisting),
            "new": len(new),
        },
    }
