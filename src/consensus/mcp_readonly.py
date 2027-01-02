"""Pure-stdlib read-only MCP stdio server for contained repository inspection."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

IGNORED_DIRS = frozenset({
    ".git",
    ".venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".planning",
    ".claude",
    ".codex",
    ".gemini",
    ".agents",
    ".consensus",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "target",
    "coverage",
})

MAX_READ_FILE_BYTES = 2 * 1024 * 1024

EXCLUDED_EXTENSIONS = frozenset({
    ".md",
    ".mdx",
    ".markdown",
})

READ_ONLY_ANNOTATIONS = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_files",
        "description": "List sorted relative file paths under a subdirectory of the repository root.",
        "annotations": READ_ONLY_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "subdir": {
                    "type": "string",
                    "description": "Relative subdirectory path inside the repository root.",
                    "default": ".",
                },
                "max_files": {
                    "type": "integer",
                    "description": "Maximum number of file paths to return.",
                    "default": 200,
                    "minimum": 1,
                    "maximum": 1000,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "read_file",
        "description": "Read a UTF-8 text file inside the repository root with 1-indexed line numbers.",
        "annotations": READ_ONLY_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative file path inside the repository root.",
                },
                "start_line": {
                    "type": "integer",
                    "description": "First line to read (1-indexed, inclusive).",
                    "default": 1,
                    "minimum": 1,
                },
                "end_line": {
                    "type": "integer",
                    "description": "Last line to read (1-indexed, inclusive; capped at 400 lines per call).",
                    "default": 400,
                    "minimum": 1,
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_text",
        "description": "Case-insensitive substring search across text files under the repository root.",
        "annotations": READ_ONLY_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Literal substring to search for (case-insensitive).",
                },
                "max_matches": {
                    "type": "integer",
                    "description": "Maximum number of matching lines to return.",
                    "default": 100,
                    "minimum": 1,
                    "maximum": 500,
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
]


class ReadOnlyRepoServer:
    """Handles MCP JSON-RPC requests restricted strictly to a root directory."""

    def __init__(
        self,
        root: Path,
        exclude_markdown: bool = True,
        extra_roots: list[Path] | None = None,
    ) -> None:
        self.root = root.resolve()
        self.exclude_markdown = exclude_markdown
        self.extra_roots = [p.resolve() for p in (extra_roots or []) if p.is_dir()]

    def _resolve_contained(self, rel_path: str) -> Path:
        raw = Path(rel_path)
        if raw.is_absolute():
            candidate = raw.resolve()
        else:
            candidate = (self.root / raw).resolve()
        allowed = (self.root, *self.extra_roots)
        if not any(candidate.is_relative_to(base) for base in allowed):
            if not self.extra_roots:
                raise ValueError(f"Path escapes repository root: {rel_path!r}")
            raise ValueError(
                f"Path escapes allowed session directories: {rel_path!r}"
            )
        return candidate

    def _display_path(self, target: Path) -> str:
        resolved = target.resolve()
        if resolved.is_relative_to(self.root):
            return resolved.relative_to(self.root).as_posix()
        for extra in self.extra_roots:
            if resolved.is_relative_to(extra):
                return f"{extra.name}/{resolved.relative_to(extra).as_posix()}"
        return resolved.as_posix()

    def _iter_files(self, base: Path) -> list[Path]:
        files: list[Path] = []
        resolved_base = base.resolve()
        if resolved_base.is_file():
            if not (self.exclude_markdown and resolved_base.suffix.lower() in EXCLUDED_EXTENSIONS):
                return [resolved_base]
            return []
        allowed = (self.root, *self.extra_roots)
        for dirpath, dirnames, filenames in os.walk(resolved_base):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            cur = Path(dirpath)
            for fname in sorted(filenames):
                entry = cur / fname
                try:
                    resolved = entry.resolve()
                except OSError:
                    continue
                if not any(resolved.is_relative_to(a) for a in allowed):
                    continue
                if self.exclude_markdown and resolved.suffix.lower() in EXCLUDED_EXTENSIONS:
                    continue
                files.append(resolved)
        return files

    def list_files(self, subdir: str = ".", max_files: int = 200) -> str:
        target = self._resolve_contained(subdir)
        if not target.exists():
            raise FileNotFoundError(f"Directory not found: {subdir!r}")
        if not target.is_dir():
            raise NotADirectoryError(f"Not a directory: {subdir!r}")

        limit = max(1, min(int(max_files), 1000))
        rels: list[str] = []
        seen: set[Path] = set()
        roots_to_scan = [target]
        if target == self.root and self.extra_roots:
            for extra in self.extra_roots:
                if not extra.is_relative_to(self.root):
                    roots_to_scan.append(extra)
        for scan_root in roots_to_scan:
            for path in self._iter_files(scan_root):
                if path in seen:
                    continue
                seen.add(path)
                rels.append(self._display_path(path))
                if len(rels) >= limit:
                    break
            if len(rels) >= limit:
                break
        if not rels:
            return "(no files found)"
        return "\n".join(rels)

    def read_file(self, path: str, start_line: int = 1, end_line: int = 400) -> str:
        target = self._resolve_contained(path)
        if not target.exists():
            raise FileNotFoundError(f"File not found: {path!r}")
        if not target.is_file():
            raise IsADirectoryError(f"Not a file: {path!r}")
        if self.exclude_markdown and target.suffix.lower() in EXCLUDED_EXTENSIONS:
            raise ValueError(
                "Markdown files (*.md) are excluded to ensure fresh code-only analysis."
            )
        file_size = target.stat().st_size
        if file_size > MAX_READ_FILE_BYTES:
            raise ValueError(
                f"File exceeds {MAX_READ_FILE_BYTES // (1024 * 1024)} MB read limit: "
                f"{self._display_path(target)} ({file_size:,} bytes)"
            )

        start = max(1, int(start_line))
        end = max(start, min(int(end_line), start + 399))

        text = target.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        total = len(lines)
        if total == 0:
            return "(empty file)"
        if start > total:
            return f"(start_line {start} exceeds file length {total})"

        slice_end = min(end, total)
        formatted = [
            f"{lineno}: {lines[lineno - 1]}"
            for lineno in range(start, slice_end + 1)
        ]
        header = f"# {self._display_path(target)} (lines {start}-{slice_end} of {total})"
        return "\n".join([header, *formatted])

    def search_text(self, query: str, max_matches: int = 100) -> str:
        if not query:
            raise ValueError("query must be non-empty")
        needle = query.lower()
        limit = max(1, min(int(max_matches), 500))
        matches: list[str] = []
        seen: set[Path] = set()
        roots_to_scan = [self.root]
        for extra in self.extra_roots:
            if not extra.is_relative_to(self.root):
                roots_to_scan.append(extra)

        for scan_root in roots_to_scan:
            for path in self._iter_files(scan_root):
                if path in seen:
                    continue
                seen.add(path)
                try:
                    if path.stat().st_size > MAX_READ_FILE_BYTES:
                        continue
                    content = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                rel = self._display_path(path)
                for lineno, line in enumerate(content.splitlines(), start=1):
                    if needle in line.lower():
                        matches.append(f"{rel}:{lineno}: {line}")
                        if len(matches) >= limit:
                            return "\n".join(matches)

        if not matches:
            return "(no matches)"
        return "\n".join(matches)

    def handle_request(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        msg_id = message.get("id")
        params = message.get("params") or {}

        # Notifications have no id and receive no response.
        if msg_id is None:
            return None

        if method == "initialize":
            client_version = params.get("protocolVersion") or "2024-11-05"
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": client_version,
                    "capabilities": {
                        "tools": {},
                    },
                    "serverInfo": {
                        "name": "consensus_ro",
                        "version": "0.1.0",
                    },
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"tools": TOOLS},
            }

        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments") or {}
            try:
                if tool_name == "list_files":
                    text = self.list_files(
                        subdir=arguments.get("subdir", "."),
                        max_files=arguments.get("max_files", 200),
                    )
                elif tool_name == "read_file":
                    text = self.read_file(
                        path=arguments["path"],
                        start_line=arguments.get("start_line", 1),
                        end_line=arguments.get("end_line", 400),
                    )
                elif tool_name == "search_text":
                    text = self.search_text(
                        query=arguments["query"],
                        max_matches=arguments.get("max_matches", 100),
                    )
                else:
                    return {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {"code": -32602, "message": f"Unknown tool: {tool_name!r}"},
                    }
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": text}],
                        "isError": False,
                    },
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method!r}"},
        }


def serve_stdio(root: Path, extra_roots: list[Path] | None = None) -> int:
    server = ReadOnlyRepoServer(root, extra_roots=extra_roots)
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    for line in sys.stdin:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            message = json.loads(stripped)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        if not isinstance(message, dict):
            continue

        response = server.handle_request(message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only stdio MCP server for Consensus.")
    parser.add_argument(
        "--root",
        type=Path,
        required=True,
        help="Repository root directory to expose read-only.",
    )
    parser.add_argument(
        "--extra-root",
        type=Path,
        action="append",
        default=[],
        help="Additional explicitly approved read-only directory (repeatable).",
    )
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        raise SystemExit(f"Root directory does not exist: {args.root}")
    return serve_stdio(args.root, extra_roots=args.extra_root)


if __name__ == "__main__":
    raise SystemExit(main())
