"""Tests for standalone packaging helpers: persistent DB path, port selection, web dist, CLI."""

from __future__ import annotations

import socket
import sys
from pathlib import Path

import pytest

from consensus.api import _resolve_web_dist
from consensus.config import get_default_db_path
from consensus.server import _find_available_port, main as server_main


def test_get_default_db_path_env_override_and_windows_default(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    custom = tmp_path / "custom.db"
    monkeypatch.setenv("CONSENSUS_DB_PATH", str(custom))
    assert get_default_db_path() == custom.resolve()

    monkeypatch.delenv("CONSENSUS_DB_PATH", raising=False)
    if sys.platform == "win32":
        fake_local = tmp_path / "LocalAppData"
        monkeypatch.setenv("LOCALAPPDATA", str(fake_local))
        assert get_default_db_path() == (fake_local / "Consensus" / "consensus.db").resolve()


def test_find_available_port_skips_occupied_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        occupied_port = busy.getsockname()[1]

        chosen = _find_available_port("127.0.0.1", occupied_port, max_tries=10)
        assert chosen != occupied_port
        assert chosen >= occupied_port


def test_resolve_web_dist_respects_explicit_override(tmp_path: Path) -> None:
    missing = tmp_path / "no_dist"
    assert _resolve_web_dist(missing) == missing
    resolved_default = _resolve_web_dist(None)
    assert resolved_default is not None
    assert resolved_default.is_dir()


def test_server_cli_help_exits_zero() -> None:
    with pytest.raises(SystemExit) as exc:
        server_main(["--help"])
    assert exc.value.code == 0
