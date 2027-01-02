"""Tests for CLI auto-discovery, static pre-scan engine, audit profiles, and enriched schemas."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from consensus.api import create_app
from consensus.audit_profiles import AUDIT_PROFILES
from consensus.cli_discovery import discover_installed_clis
from consensus.prescan import prescan_repository
from consensus.schemas import ConsensusReport, Round1Output, export_strict_json_schema
from test_orchestrator import MockProvider


def test_discover_installed_clis_returns_structured_entries() -> None:
    def _fake_which(name: str) -> str | None:
        if name == "aider":
            return "/usr/local/bin/aider"
        return None

    with (
        patch("consensus.cli_discovery.find_provider_bin", return_value=None),
        patch("consensus.cli_discovery.shutil.which", side_effect=_fake_which),
        patch("consensus.cli_discovery._EXTRA_BIN_DIRS", ()),
    ):
        found = discover_installed_clis()

    assert len(found) == 1
    item = found[0]
    assert item["id"] == "aider"
    assert item["suggested_provider"] == "custom_cli"
    assert item["suggested_args"] == [
        "--chat-mode",
        "ask",
        "--no-auto-commits",
        "--yes-always",
        "--message",
        "{prompt}",
    ]
    assert item["read_only_verified"] is True
    assert "binary_path" in item and item["binary_path"]


def test_prescan_detects_signals_and_excludes_markdown_and_test_mocks(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "\n".join([
            "# TODO: wire real auth check",
            "def get_items():",
            "    return dummy_list",
            "def export():",
            "    raise NotImplementedError('pending')",
            "def safe_run():",
            "    try:",
            "        x = 1",
            "    except Exception: pass",
        ]),
        encoding="utf-8",
    )
    (tmp_path / "test_app.py").write_text(
        "mock_data = {'a': 1}\nplaceholder = True\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text(
        "TODO: dummy placeholder NotImplementedError\n",
        encoding="utf-8",
    )

    result = prescan_repository(tmp_path)
    assert result["total_files"] == 2  # excludes README.md
    assert ".py" in result["languages"]
    assert result["summary_counts"]["todo_fixme"] == 1
    assert result["summary_counts"]["placeholder_mock"] == 1  # skips test_app.py
    assert result["summary_counts"]["not_implemented"] == 1
    assert result["summary_counts"]["empty_error_handler"] == 1
    assert all(not lead["file_path"].endswith(".md") for lead in result["leads"])


def test_schemas_include_root_cause_suggested_fix_and_audit_categories() -> None:
    r1_schema = export_strict_json_schema(Round1Output)
    finding_props = r1_schema["$defs"]["Finding"]["properties"]
    assert "root_cause" in finding_props
    assert "suggested_fix" in finding_props

    cat_enum = r1_schema["$defs"]["Finding"]["properties"]["category"]["enum"]
    for expected in ("placeholder_mock", "incomplete_impl", "gray_area", "improvement"):
        assert expected in cat_enum

    report_schema = export_strict_json_schema(ConsensusReport)
    cf_props = report_schema["$defs"]["ConsensusFinding"]["properties"]
    assert "root_cause" in cf_props
    assert "suggested_fix" in cf_props


async def test_discovery_profiles_and_prescan_api_endpoints(tmp_path: Path) -> None:
    (tmp_path / "service.py").write_text("# FIXME: handle timeout\n", encoding="utf-8")
    app = create_app(
        db_path=tmp_path / "disc_api.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            disc = await client.get("/api/providers/discover-clis")
            assert disc.status_code == 200
            assert isinstance(disc.json()["clis"], list)

            profs = await client.get("/api/audit-profiles")
            assert profs.status_code == 200
            assert len(profs.json()["profiles"]) == len(AUDIT_PROFILES)
            assert any(p["id"] == "full_deep_audit" for p in profs.json()["profiles"])

            created = await client.post(
                "/api/sessions",
                json={
                    "title": "Prescan Session",
                    "target_dir": str(tmp_path),
                    "task": "Full audit",
                    "max_rounds": 3,
                },
            )
            sid = created.json()["session"]["id"]

            ps = await client.get(f"/api/sessions/{sid}/prescan")
            assert ps.status_code == 200
            data = ps.json()["prescan"]
            assert data["total_files"] == 1
            assert data["summary_counts"]["todo_fixme"] == 1
