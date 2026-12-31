"""Unit tests for the pure-stdlib read-only stdio MCP server."""

from __future__ import annotations

from pathlib import Path

import pytest

from consensus.mcp_readonly import ReadOnlyRepoServer


def _make_repo(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "app.py").write_text("line1\nhello world\nline3\n", encoding="utf-8")
    sub = tmp_path / "pkg"
    sub.mkdir()
    (sub / "mod.py").write_text("def greet():\n    return 'Hello'\n", encoding="utf-8")
    ignored = tmp_path / ".git"
    ignored.mkdir()
    (ignored / "config").write_text("should be ignored hello\n", encoding="utf-8")
    return tmp_path


def test_list_files_ignores_noisy_dirs(tmp_path: Path) -> None:
    server = ReadOnlyRepoServer(_make_repo(tmp_path))
    listing = server.list_files()
    assert listing.splitlines() == ["app.py", "pkg/mod.py"]


def test_read_file_line_numbered_and_range(tmp_path: Path) -> None:
    server = ReadOnlyRepoServer(_make_repo(tmp_path))
    text = server.read_file("app.py", start_line=2, end_line=3)
    assert "2: hello world" in text
    assert "3: line3" in text
    assert "1: line1" not in text


def test_search_text_case_insensitive_and_ignores_git(tmp_path: Path) -> None:
    server = ReadOnlyRepoServer(_make_repo(tmp_path))
    result = server.search_text("hello")
    lines = result.splitlines()
    assert lines == [
        "app.py:2: hello world",
        "pkg/mod.py:2:     return 'Hello'",
    ]


def test_path_traversal_is_rejected(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path / "repo")
    outside = tmp_path / "secret.txt"
    outside.write_text("top secret", encoding="utf-8")
    server = ReadOnlyRepoServer(repo)

    with pytest.raises(ValueError, match="escapes repository root"):
        server.read_file("../secret.txt")
    with pytest.raises(ValueError, match="escapes repository root"):
        server.list_files("..")
    with pytest.raises(ValueError, match="escapes repository root"):
        server.read_file(str(outside))


def test_jsonrpc_lifecycle_and_tool_calls(tmp_path: Path) -> None:
    server = ReadOnlyRepoServer(_make_repo(tmp_path))

    init_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        }
    )
    assert init_resp is not None
    assert init_resp["result"]["protocolVersion"] == "2025-03-26"
    assert init_resp["result"]["serverInfo"]["name"] == "consensus_ro"

    assert (
        server.handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    )

    list_resp = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    tool_names = [t["name"] for t in list_resp["result"]["tools"]]
    assert tool_names == ["list_files", "read_file", "search_text"]
    for tool in list_resp["result"]["tools"]:
        assert tool["annotations"]["readOnlyHint"] is True

    call_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "read_file", "arguments": {"path": "app.py"}},
        }
    )
    assert call_resp is not None
    assert call_resp["result"]["isError"] is False
    assert "2: hello world" in call_resp["result"]["content"][0]["text"]

    err_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "read_file", "arguments": {"path": "../escape.py"}},
        }
    )
    assert err_resp is not None
    assert err_resp["result"]["isError"] is True
    assert "escapes repository root" in err_resp["result"]["content"][0]["text"]


def test_markdown_and_agent_dirs_are_excluded(tmp_path: Path) -> None:
    repo = _make_repo(tmp_path)
    (repo / "README.md").write_text("prior notes hello\n", encoding="utf-8")
    (repo / "GUIDE.mdx").write_text("mdx notes hello\n", encoding="utf-8")
    (repo / "SPEC.markdown").write_text("markdown notes hello\n", encoding="utf-8")
    planning = repo / ".planning"
    planning.mkdir()
    (planning / "STATE.md").write_text("state hello\n", encoding="utf-8")
    (planning / "notes.txt").write_text("planning txt hello\n", encoding="utf-8")
    dot_claude = repo / ".claude"
    dot_claude.mkdir()
    (dot_claude / "settings.json").write_text("{\"hello\": true}\n", encoding="utf-8")

    server = ReadOnlyRepoServer(repo)
    assert server.list_files().splitlines() == ["app.py", "pkg/mod.py"]

    matches = server.search_text("hello").splitlines()
    assert matches == [
        "app.py:2: hello world",
        "pkg/mod.py:2:     return 'Hello'",
    ]

    with pytest.raises(ValueError, match="Markdown files"):
        server.read_file("README.md")

    md_resp = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "read_file", "arguments": {"path": "README.md"}},
        }
    )
    assert md_resp is not None
    assert md_resp["result"]["isError"] is True
    assert "Markdown files" in md_resp["result"]["content"][0]["text"]
