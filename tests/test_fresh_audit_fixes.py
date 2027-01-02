"""Comprehensive regression tests covering all findings from the fresh deep audit."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from consensus.api import create_app
from consensus.cli_discovery import CLI_CATALOG, discover_installed_clis
from consensus.config import AgentPersona, get_default_db_path
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.mcp_readonly import MAX_READ_FILE_BYTES, ReadOnlyRepoServer
from consensus.orchestrator import (
    ConsensusOrchestrator,
    compute_consensus_matrix,
    compute_session_telemetry,
)
from consensus.prescan import prescan_repository
from consensus.providers.api_provider import ApiModelProvider, _is_local_base_url
from consensus.providers.base import AuthStatus, ModelProvider, RunRequest, RunResult
from consensus.providers.custom_cli import CustomCliProvider
from consensus.renderers import (
    render_plan_markdown,
    render_playbook_markdown,
    render_report_markdown,
    render_session_bundle_markdown,
)
from consensus.schemas import (
    ConsensusReport,
    FinalImplementationPlan,
    FinalProjectPlaybook,
    Round1Output,
)
from consensus.server import main as server_main
from test_orchestrator import MockProvider, _sample_finding


def test_disabled_member_does_not_block_matrix_or_hard_disagreements_and_case_insensitive(
    tmp_path: Path,
) -> None:
    entries = [
        {
            "codename": "Atlas",
            "phase": "analysis",
            "round_number": 1,
            "round_type": "blind_review",
            "success": True,
            "payload": {"findings": [{"id": "ATLAS-01", "title": "Bug A", "severity": "high"}]},
        },
        {
            "codename": "Nova",
            "phase": "analysis",
            "round_number": 1,
            "round_type": "blind_review",
            "success": True,
            "payload": {"findings": [{"id": "NOVA-01", "title": "Bug B", "severity": "medium"}]},
        },
        {
            "codename": "Nova",
            "phase": "analysis",
            "round_number": 2,
            "round_type": "cross_critique",
            "success": True,
            "payload": {
                "critiques": [
                    {"target_agent": "atlas", "target_finding_id": "ATLAS-01", "stance": "DISAGREE"}
                ]
            },
        },
        {
            "codename": "Orion",
            "phase": "analysis",
            "round_number": 2,
            "round_type": "cross_critique",
            "success": True,
            "payload": {
                "critiques": [
                    {"target_agent": "ATLAS", "target_finding_id": "ATLAS-01", "stance": "PARTIALLY_AGREE"},
                    {"target_agent": "Nova", "target_finding_id": "NOVA-01", "stance": "AGREE"},
                ]
            },
        },
        {
            "codename": "Atlas",
            "phase": "analysis",
            "round_number": 2,
            "round_type": "cross_critique",
            "success": True,
            "payload": {
                "critiques": [
                    {"target_agent": "Nova", "target_finding_id": "NOVA-01", "stance": "AGREE"}
                ]
            },
        },
        {
            "codename": "Atlas",
            "phase": "analysis",
            "round_number": 3,
            "round_type": "revision",
            "success": True,
            "payload": {
                "updated_findings": [{"id": "ATLAS-01", "title": "Bug A", "severity": "high"}],
                "responses": [
                    {"from_agent": "orion", "finding_id": "ATLAS-01", "resolution": "REVISED"}
                ],
            },
        },
    ]

    # Nova was disabled mid-session; active team is ["Atlas", "Orion"].
    mat = compute_consensus_matrix(entries, "analysis", ["Atlas", "Orion"])
    assert mat["active_codenames"] == ["Atlas", "Orion"]
    rows = {r["id"]: r for r in mat["rows"]}
    # Case-insensitive from_agent ("orion") resolved Orion's PARTIALLY_AGREE -> AGREE
    assert rows["ATLAS-01"]["stances"]["Orion"] == "AGREE"
    # Disabled Nova's DISAGREE does not block Atlas + Orion consensus
    assert mat["agreed_items"] == 2
    assert mat["total_items"] == 2

    orch = ConsensusOrchestrator(db=BlackboardDB(tmp_path / "m.db"), event_bus=SessionEventBus())
    assert orch._has_hard_disagreements(entries, "analysis", ["Atlas", "Orion"]) is False
    assert orch._has_hard_disagreements(entries, "analysis", ["Atlas", "Nova", "Orion"]) is True


def test_readonly_server_extra_roots_list_search_size_limit_and_prescan_extra(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    extra = tmp_path / "shared_lib"
    dist_dir = root / "dist"
    for d in (root, extra, dist_dir):
        d.mkdir()
    (root / "main.py").write_text("TOKEN_ALPHA = 1\n", encoding="utf-8")
    (dist_dir / "bundle.js").write_text("TOKEN_ALPHA = 999\n", encoding="utf-8")
    (extra / "helper.py").write_text("# TODO: verify TOKEN_ALPHA\n", encoding="utf-8")
    (extra / "NOTES.md").write_text("TOKEN_ALPHA in markdown\n", encoding="utf-8")
    (root / "huge.txt").write_bytes(b"a" * (MAX_READ_FILE_BYTES + 16))

    server = ReadOnlyRepoServer(root, extra_roots=[extra])

    # list_files lists both root and extra_roots (skipping dist/ and *.md)
    listed = server.list_files()
    assert "main.py" in listed
    assert "shared_lib/helper.py" in listed
    assert "dist/bundle.js" not in listed
    assert "NOTES.md" not in listed

    # list_files directly targeting extra_root also works
    extra_listed = server.list_files(subdir=str(extra))
    assert "shared_lib/helper.py" in extra_listed

    # search_text searches across root AND extra_roots
    found = server.search_text("TOKEN_ALPHA")
    assert "main.py:1:" in found
    assert "shared_lib/helper.py:1:" in found
    assert "dist/bundle.js" not in found
    assert "NOTES.md" not in found

    # read_file rejects oversized files cleanly
    with pytest.raises(ValueError, match="read limit"):
        server.read_file("huge.txt")

    # prescan_repository includes approved extra_dirs and skips .db-wal/.db-shm
    (root / "state.db-wal").write_text("TODO placeholder\n", encoding="utf-8")
    ps = prescan_repository(root, extra_dirs=[extra])
    assert any(lead["file_path"] == "shared_lib/helper.py" for lead in ps["leads"])
    assert not any(lead["file_path"].endswith(".db-wal") for lead in ps["leads"])


def test_cli_discovery_readonly_safety_and_localization() -> None:
    by_id = {c["id"]: c for c in CLI_CATALOG}
    assert "-y" not in by_id["cline"]["suggested_args"]
    assert "--chat-mode" in by_id["aider"]["suggested_args"]
    assert "ask" in by_id["aider"]["suggested_args"]
    assert "--no-auto-commits" in by_id["aider"]["suggested_args"]
    assert by_id["aider"]["read_only_verified"] is True
    assert by_id["cline"]["read_only_verified"] is False

    with (
        patch("consensus.cli_discovery.find_provider_bin", return_value=None),
        patch("consensus.cli_discovery.shutil.which", side_effect=lambda n: "/bin/aider" if n == "aider" else None),
        patch("consensus.cli_discovery._EXTRA_BIN_DIRS", ()),
    ):
        en_items = discover_installed_clis("en")
        de_items = discover_installed_clis("de")
    assert en_items[0]["description"] != de_items[0]["description"]
    assert "read-only" in en_items[0]["description"].lower()
    assert "nur-lese" in de_items[0]["description"].lower()


async def test_api_keys_encrypted_at_rest_and_legacy_plaintext_readable(tmp_path: Path) -> None:
    db_file = tmp_path / "keys.db"
    db = BlackboardDB(db_file)
    await db.init()

    saved = await db.save_api_key("TestKey", "sk-super-secret-value-1234")
    assert saved["masked"] == "sk-s...1234"
    assert await db.get_api_key_secret(saved["id"]) == "sk-super-secret-value-1234"

    # Inspect raw SQLite row on Windows to confirm DPAPI encryption
    with sqlite3.connect(str(db_file)) as conn:
        raw_secret = conn.execute("SELECT secret FROM api_keys WHERE id = ?", (saved["id"],)).fetchone()[0]
        if sys.platform == "win32":
            assert raw_secret.startswith("dpapi:")
            assert "sk-super-secret-value-1234" not in raw_secret
        # Insert a legacy plaintext row directly and confirm transparent decryption/masking
        conn.execute(
            "INSERT INTO api_keys (id, label, secret, created_at) VALUES (?, ?, ?, ?)",
            ("legacy1", "Legacy", "sk-legacy-plain-9999", "2026-01-01T00:00:00Z"),
        )
        conn.commit()

    assert await db.get_api_key_secret("legacy1") == "sk-legacy-plain-9999"
    listed = {k["id"]: k for k in await db.list_api_keys()}
    assert listed["legacy1"]["masked"] == "sk-l...9999"


async def test_server_remote_bind_guard_and_bearer_token_middleware(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Refuses non-loopback host without --allow-remote
    with pytest.raises(SystemExit) as exc_info:
        server_main(["--host", "0.0.0.0", "--no-browser"])
    assert exc_info.value.code == 2

    # When CAIRENSUS_API_TOKEN is set, API routes require Bearer token (except /api/health)
    monkeypatch.setenv("CAIRENSUS_API_TOKEN", "secret-token-xyz")
    app = create_app(
        db_path=tmp_path / "auth.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            assert (await client.get("/api/health")).status_code == 200
            assert (await client.get("/api/sessions")).status_code == 401
            assert (
                await client.get("/api/sessions", headers={"Authorization": "Bearer wrong"})
            ).status_code == 401
            assert (
                await client.get("/api/sessions", headers={"Authorization": "Bearer secret-token-xyz"})
            ).status_code == 200
            assert (
                await client.get("/api/sessions?token=secret-token-xyz")
            ).status_code == 200


async def test_api_provider_security_gemini_accumulation_and_reasoning_fallback(
    tmp_path: Path,
) -> None:
    assert _is_local_base_url("http://localhost:11434/v1") is True
    assert _is_local_base_url("http://127.0.0.1:8080/v1") is True
    assert _is_local_base_url("https://evil-localhost.com/v1") is False
    assert _is_local_base_url("https://api.openai.com/v1") is False

    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    final_obj = {
        "summary": "OK",
        "findings": [_sample_finding("API-01")],
        "open_questions": [],
    }

    # 1) OpenAI non-reasoning model omits reasoning_effort
    seen_openai_bodies: list[dict] = []

    async def _openai_handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode())
        seen_openai_bodies.append(body)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": json.dumps(final_obj)}}],
                "usage": {"prompt_tokens": 500, "completion_tokens": 100},
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_openai_handler)) as client:
        prov = ApiModelProvider("openai_api", http_client=client)
        res = await prov.run(
            RunRequest(
                persona=AgentPersona(
                    codename="Local",
                    provider="openai_api",
                    model="gpt-4o",
                    effort="medium",
                    api_base_url="http://127.0.0.1:11434/v1",
                ),
                target_dir=tmp_path,
                system_prompt="sys",
                user_prompt="usr",
                output_schema=Round1Output,
            )
        )
    assert res.success is True
    assert "reasoning_effort" not in seen_openai_bodies[0]
    assert res.usage is not None
    assert res.usage.context_window == 200_000
    assert res.usage.context_fill_pct is not None and res.usage.context_fill_pct > 0

    # 2) Gemini accumulates total_tokens across tool rounds (13 + 26 = 39, not overwritten with 26)
    async def _gemini_handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode())
        if len(body["contents"]) == 1:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"role": "model", "parts": [{"functionCall": {"name": "list_files", "args": {}}}]}}
                    ],
                    "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 4, "totalTokenCount": 13},
                },
            )
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(final_obj)}]}}],
                "usageMetadata": {"promptTokenCount": 15, "candidatesTokenCount": 11, "totalTokenCount": 26},
            },
        )

    async def _secret(_id: str) -> str | None:
        return "AIza-test-key"

    async with httpx.AsyncClient(transport=httpx.MockTransport(_gemini_handler)) as client:
        gprov = ApiModelProvider("gemini_api", secret_resolver=_secret, http_client=client)
        gres = await gprov.run(
            RunRequest(
                persona=AgentPersona(codename="Gem", provider="gemini_api", model="gemini-2.5-pro", api_key_id="k1"),
                target_dir=tmp_path,
                system_prompt="sys",
                user_prompt="usr",
                output_schema=Round1Output,
            )
        )
    assert gres.success is True
    assert gres.usage is not None
    assert gres.usage.total_tokens == 39


def test_telemetry_sums_sequential_synthesis_and_multi_attempt_signoff_batches() -> None:
    entries = [
        {"codename": "Atlas", "phase": "analysis", "round_number": 3, "round_type": "synthesis", "duration_seconds": 120.0, "usage": {"total_tokens": 5000}},
        {"codename": "Nova", "phase": "analysis", "round_number": 3, "round_type": "report_signoff", "duration_seconds": 40.0, "usage": {"total_tokens": 1000}},
        {"codename": "Orion", "phase": "analysis", "round_number": 3, "round_type": "report_signoff", "duration_seconds": 55.0, "usage": {"total_tokens": 1200}},
        {"codename": "Atlas", "phase": "analysis", "round_number": 3, "round_type": "synthesis", "duration_seconds": 80.0, "usage": {"total_tokens": 4000}},
        {"codename": "Nova", "phase": "analysis", "round_number": 3, "round_type": "report_signoff", "duration_seconds": 30.0, "usage": {"total_tokens": 800}},
        {"codename": "Orion", "phase": "analysis", "round_number": 3, "round_type": "report_signoff", "duration_seconds": 25.0, "usage": {"total_tokens": 900}},
    ]
    tel = compute_session_telemetry(entries, ["Atlas", "Nova", "Orion"])
    # Synthesis: 120 + 80 = 200; Signoff batch 0: max(40, 55) = 55; Signoff batch 1: max(30, 25) = 30 -> total = 285s
    assert tel["phases"]["analysis"]["duration_seconds"] == pytest.approx(285.0)
    assert tel["total_tokens"] == 12900


async def test_round1_all_failed_stops_without_running_round2_and_signoff_retry_rejected(
    tmp_path: Path,
) -> None:
    class _AlwaysFailProvider(ModelProvider):
        def __init__(self, kind) -> None:
            self.provider_kind = kind

        async def check_auth(self, persona: AgentPersona | None = None) -> AuthStatus:
            return AuthStatus(provider=self.provider_kind, binary_path="/mock", authenticated=True, detail="ok")

        async def run(self, request: RunRequest) -> RunResult:
            return RunResult(
                codename=request.persona.codename,
                provider=self.provider_kind,
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=0.01,
                error="Limit doldu: quota exceeded",
            )

    app = create_app(
        db_path=tmp_path / "fail_r1.db",
        provider_factory=lambda kind: _AlwaysFailProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            c = await client.post(
                "/api/sessions",
                json={"title": "Fail R1", "target_dir": str(tmp_path), "task": "t", "max_rounds": 3},
            )
            sid = c.json()["session"]["id"]
            await client.post(f"/api/sessions/{sid}/start-analysis")
            for _ in range(40):
                d = (await client.get(f"/api/sessions/{sid}")).json()
                if d["session"]["status"] == "failed" and not d["is_running"]:
                    break
                await asyncio.sleep(0.05)

            final = (await client.get(f"/api/sessions/{sid}")).json()
            assert final["session"]["status"] == "failed"
            # Must stop after Round 1 (no cross_critique entries!)
            assert all(e["round_type"] == "blind_review" for e in final["entries"])

            # Verify retrying a failed report_signoff entry returns HTTP 400 (never 500/crash)
            db = BlackboardDB(tmp_path / "fail_r1.db")
            bad_signoff = await db.add_entry(
                session_id=sid,
                phase="analysis",
                round_number=3,
                round_type="report_signoff",
                codename="Orion",
                provider="agy",
                model="m",
                success=False,
                payload=None,
                error="boom",
                duration_seconds=0.1,
            )
            retry_resp = await client.post(f"/api/sessions/{sid}/entries/{bad_signoff['id']}/retry")
            assert retry_resp.status_code == 400


def test_multilingual_markdown_renderers_en_de_zh() -> None:
    report = ConsensusReport(
        executive_summary="Clean summary.",
        agreed_findings=[],
        unresolved_disagreements=[],
        open_questions=["Use PostgreSQL?"],
        contributing_agents=["Atlas", "Nova"],
    )
    en_md = render_report_markdown(report, language="en")
    de_md = render_report_markdown(report, language="de")
    zh_md = render_report_markdown(report, language="zh")
    assert "# Consensus Analysis Report" in en_md
    assert "## Open Questions" in en_md
    assert "# Konsens-Analysebericht" in de_md
    assert "# 共识分析报告" in zh_md

    plan = FinalImplementationPlan(
        summary="Plan summary.",
        steps=[],
        risks_and_mitigations=[],
        verification_checklist=["Run pytest"],
        rollback_plan="git revert",
        agreed_by=["Atlas"],
    )
    assert "# Step-by-Step Implementation Plan" in render_plan_markdown(plan, language="en")

    pb = FinalProjectPlaybook(
        summary="Kit summary.",
        task_list=[],
        checklists=[],
        tech_stack=[],
        project_workflows=[],
        project_rules=[],
        recommended_skills=[],
        agreed_by=["Atlas"],
    )
    assert "# Project Playbook" in render_playbook_markdown(pb, language="en")

    bundle_en = render_session_bundle_markdown(
        session={
            "id": "s1",
            "title": "EN Session",
            "target_dir": "/repo",
            "task": "audit",
            "team": [{"codename": "Atlas"}],
            "status": "completed",
            "phase": "analysis",
            "current_round": 3,
            "max_rounds": 3,
            "language": "en",
        },
        entries=[],
        notes=[],
        matrices={},
        report_artifact=None,
        plan_artifact=None,
    )
    assert "# Cairensus Full Session Archive" in bundle_en


def test_env_var_cairensus_prefix_overrides_legacy_consensus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy = tmp_path / "legacy.db"
    modern = tmp_path / "modern.db"
    monkeypatch.setenv("CONSENSUS_DB_PATH", str(legacy))
    assert get_default_db_path() == legacy.resolve()
    monkeypatch.setenv("CAIRENSUS_DB_PATH", str(modern))
    assert get_default_db_path() == modern.resolve()


def test_playbook_peer_latest_updates_includes_all_six_sections(tmp_path: Path) -> None:
    orch = ConsensusOrchestrator(db=BlackboardDB(tmp_path / "pb.db"), event_bus=SessionEventBus())
    entries = [
        {
            "codename": "Nova",
            "phase": "playbook",
            "round_number": 2,
            "round_type": "playbook_critique",
            "success": True,
            "payload": {
                "missing_tasks": [{"id": "NOVA-TNEW-1"}],
                "missing_rules": [{"id": "NOVA-RNEW-1"}],
                "missing_skills": [{"id": "NOVA-SKNEW-1"}],
            },
        },
        {
            "codename": "Nova",
            "phase": "playbook",
            "round_number": 3,
            "round_type": "playbook_revision",
            "success": True,
            "payload": {
                "responses": [],
                "updated_task_list": [{"id": "T-1"}],
                "updated_checklists": [{"name": "QA", "items": ["check"]}],
                "updated_tech_stack": [{"name": "FastAPI"}],
                "updated_workflows": [{"id": "W-1"}],
                "updated_rules": [{"id": "R-1"}],
                "updated_skills": [{"id": "SK-1"}],
                "ready_for_consensus": True,
                "unresolved_items": [],
            },
        },
    ]
    updates = orch._peer_latest_updates(entries, "playbook", "Atlas")
    assert len(updates) == 1
    peer = updates[0]
    assert "missing_rules" in peer and "missing_skills" in peer
    rev = peer["latest_revision"]
    for key in (
        "updated_task_list",
        "updated_checklists",
        "updated_tech_stack",
        "updated_workflows",
        "updated_rules",
        "updated_skills",
    ):
        assert key in rev and rev[key]
