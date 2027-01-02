"""Regression tests for activity-aware timeout, Orion empty-response retry, directory containment, and compaction."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from consensus import __version__
from consensus.api import create_app
from consensus.config import AgentPersona
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.mcp_readonly import ReadOnlyRepoServer
from consensus.orchestrator import (
    ConsensusOrchestrator,
    _compact_blackboard_entries,
    _is_retryable_empty_or_parse_error,
    compute_session_telemetry,
)
from consensus.providers.agy import AgyCliProvider
from consensus.providers.base import RunRequest, RunResult, run_subprocess_streaming
from consensus.renderers import render_session_bundle_markdown
from consensus.schemas import SynthesisSignoffOutput
from test_orchestrator import MockProvider


async def test_streaming_activity_aware_timeout_allows_active_and_kills_silent() -> None:
    # Active process prints every 0.35s for ~1.4s total; idle timeout is 0.9s -> MUST SUCCEED
    active_script = (
        "import sys, time\n"
        "for i in range(4):\n"
        "    print(f'tick-{i}', flush=True)\n"
        "    time.sleep(0.35)\n"
    )
    rc, stdout, _ = await run_subprocess_streaming(
        [sys.executable, "-c", active_script],
        timeout_seconds=10,
        idle_timeout_seconds=0.9,
    )
    assert rc == 0
    assert "tick-3" in stdout

    # Silent hung process produces nothing for 5s; idle timeout is 0.7s -> MUST RAISE TimeoutError
    silent_script = "import time; time.sleep(5)"
    with pytest.raises(TimeoutError, match="idle timeout"):
        await run_subprocess_streaming(
            [sys.executable, "-c", silent_script],
            timeout_seconds=10,
            idle_timeout_seconds=0.7,
        )


async def test_agy_retries_once_on_empty_success_response(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print('hi')\n", encoding="utf-8")
    empty_env = json.dumps({
        "event": "result",
        "result": {"status": "SUCCESS", "response": "", "num_turns": 1},
    })
    good_payload = json.dumps({
        "approved": True,
        "revision_requests": [],
        "praise_or_confirmed_points": ["Looks accurate."],
        "summary": "Approved on retry.",
    })
    good_env = json.dumps({
        "event": "result",
        "result": {"status": "SUCCESS", "response": good_payload, "num_turns": 1},
    })

    calls = 0

    async def _fake_streaming(*args, **kwargs):
        nonlocal calls
        calls += 1
        return (0, empty_env if calls == 1 else good_env, "")

    provider = AgyCliProvider(binary_path="mock_agy")
    persona = AgentPersona(codename="Orion", provider="agy", model="gemini-4-neon-medium")
    db = BlackboardDB(tmp_path / "agy_retry.db")
    await db.init()
    orch = ConsensusOrchestrator(db=db, event_bus=SessionEventBus())
    with patch("consensus.providers.agy.run_subprocess_streaming", side_effect=_fake_streaming):
        res = await orch._run_provider_with_retry(
            provider,
            RunRequest(
                persona=persona,
                target_dir=tmp_path,
                system_prompt="sys",
                user_prompt="usr",
                output_schema=SynthesisSignoffOutput,
            ),
        )
    # Single centralized orchestrator retry: exactly 2 total subprocess runs (never 4x double retry!)
    assert calls == 2
    assert res.success is True
    assert res.parsed_output is not None
    assert res.parsed_output["approved"] is True


def test_readonly_server_enforces_root_and_allows_explicit_extra_dirs(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    extra = tmp_path / "shared"
    sibling = tmp_path / "secret"
    for d in (root, extra, sibling):
        d.mkdir()
    (root / "main.py").write_text("x = 1\n", encoding="utf-8")
    (extra / "lib.py").write_text("y = 2\n", encoding="utf-8")
    (sibling / "keys.py").write_text("SECRET = 1\n", encoding="utf-8")

    # Default: strictly root only
    strict = ReadOnlyRepoServer(root)
    assert "x = 1" in strict.read_file("main.py")
    with pytest.raises(ValueError, match="escapes repository root"):
        strict.read_file(str(extra / "lib.py"))
    with pytest.raises(ValueError, match="escapes repository root"):
        strict.read_file(str(sibling / "keys.py"))

    # With explicit extra root: extra allowed, unapproved sibling still blocked
    scoped = ReadOnlyRepoServer(root, extra_roots=[extra])
    assert "y = 2" in scoped.read_file(str(extra / "lib.py"))
    with pytest.raises(ValueError, match="escapes allowed"):
        scoped.read_file(str(sibling / "keys.py"))


def test_compact_blackboard_entries_preserves_latest_round_and_ids() -> None:
    entries = [
        {
            "codename": "Atlas",
            "provider": "claude",
            "round_number": 1,
            "round_type": "blind_review",
            "success": True,
            "payload": {"id": "ATLAS-01", "description": "A" * 2000},
        },
        {
            "codename": "Nova",
            "provider": "codex",
            "round_number": 3,
            "round_type": "revision",
            "success": True,
            "payload": {"id": "NOVA-01", "description": "B" * 2000},
        },
    ]
    compacted = _compact_blackboard_entries(entries, max_chars=2500)
    older = next(e for e in compacted if e["round_number"] == 1)
    latest = next(e for e in compacted if e["round_number"] == 3)
    assert older["payload"]["id"] == "ATLAS-01"
    assert len(older["payload"]["description"]) < 300
    assert len(latest["payload"]["description"]) == 2000  # latest round untouched!


async def test_create_session_persists_allowed_extra_dirs_and_rejects_missing(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    extra = tmp_path / "shared"
    root.mkdir()
    extra.mkdir()

    app = create_app(
        db_path=tmp_path / "extra_dirs.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            bad = await client.post(
                "/api/sessions",
                json={
                    "title": "Bad Extra",
                    "target_dir": str(root),
                    "task": "t",
                    "max_rounds": 3,
                    "allowed_extra_dirs": [str(tmp_path / "nope")],
                },
            )
            assert bad.status_code == 400

            ok = await client.post(
                "/api/sessions",
                json={
                    "title": "Good Extra",
                    "target_dir": str(root),
                    "task": "t",
                    "max_rounds": 3,
                    "allowed_extra_dirs": [str(extra)],
                },
            )
            assert ok.status_code == 201
            assert ok.json()["session"]["allowed_extra_dirs"] == [str(extra.resolve())]


@pytest.mark.parametrize("provider_kind", ["claude", "codex"])
async def test_orchestrator_universal_empty_retry_and_non_retryable_errors(
    tmp_path: Path, provider_kind: str
) -> None:
    calls: dict[str, int] = {"count": 0}
    progress_summaries: list[str] = []

    class _FlakyProvider:
        def __init__(self, kind: str) -> None:
            self.provider_kind = kind

        async def run(self, request: RunRequest) -> RunResult:
            calls["count"] += 1
            if calls["count"] == 1:
                return RunResult(
                    codename=request.persona.codename,
                    provider=request.persona.provider,
                    model=request.persona.model,
                    success=False,
                    parsed_output=None,
                    raw_stdout="",
                    raw_stderr="",
                    duration_seconds=1.5,
                    error="Could not extract valid SynthesisSignoffOutput JSON from empty response",
                )
            return RunResult(
                codename=request.persona.codename,
                provider=request.persona.provider,
                model=request.persona.model,
                success=True,
                parsed_output={
                    "approved": True,
                    "revision_requests": [],
                    "praise_or_confirmed_points": ["OK"],
                    "summary": "Retried OK",
                },
                raw_stdout="{}",
                raw_stderr="",
                duration_seconds=2.5,
            )

    class _FatalProvider:
        def __init__(self, kind: str) -> None:
            self.provider_kind = kind

        async def run(self, request: RunRequest) -> RunResult:
            calls["fatal"] = calls.get("fatal", 0) + 1
            return RunResult(
                codename=request.persona.codename,
                provider=request.persona.provider,
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=0.5,
                error="Simulated synthesis timeout",
            )

    async def _on_prog(ev) -> None:
        progress_summaries.append(ev.summary)

    db = BlackboardDB(tmp_path / f"retry_{provider_kind}.db")
    await db.init()
    orch = ConsensusOrchestrator(db=db, event_bus=SessionEventBus())
    persona = AgentPersona(codename="Atlas", provider=provider_kind, model="test-model")  # type: ignore[arg-type]
    req = RunRequest(
        persona=persona,
        target_dir=tmp_path,
        system_prompt="sys",
        user_prompt="usr",
        output_schema=SynthesisSignoffOutput,
        on_progress=_on_prog,
    )

    res = await orch._run_provider_with_retry(_FlakyProvider(provider_kind), req)  # type: ignore[arg-type]
    assert calls["count"] == 2
    assert res.success is True
    assert res.duration_seconds == pytest.approx(4.0)
    assert any("2/2" in s for s in progress_summaries)

    fatal_res = await orch._run_provider_with_retry(_FatalProvider(provider_kind), req)  # type: ignore[arg-type]
    assert calls["fatal"] == 1
    assert fatal_res.success is False
    assert _is_retryable_empty_or_parse_error(
        RunResult(
            codename="Atlas",
            provider=provider_kind,  # type: ignore[arg-type]
            model=None,
            success=False,
            parsed_output=None,
            raw_stdout="",
            raw_stderr="",
            duration_seconds=1.0,
            error="idle timeout reached",
        )
    ) is False


def test_compute_session_telemetry_parallel_wall_clock_and_bundle_summary() -> None:
    entries = [
        {
            "codename": "Atlas",
            "phase": "analysis",
            "round_number": 1,
            "round_type": "blind_review",
            "duration_seconds": 30.0,
            "usage": {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
        },
        {
            "codename": "Nova",
            "phase": "analysis",
            "round_number": 1,
            "round_type": "blind_review",
            "duration_seconds": 45.0,
            "usage": {"input_tokens": 200, "output_tokens": 100, "total_tokens": 300},
        },
        {
            "codename": "Atlas",
            "phase": "analysis",
            "round_number": 2,
            "round_type": "cross_critique",
            "duration_seconds": 20.0,
            "usage": {"input_tokens": 80, "output_tokens": 20, "total_tokens": 100},
        },
        {
            "codename": "Orion",
            "phase": "planning",
            "round_number": 1,
            "round_type": "plan_blind",
            "duration_seconds": 75.0,
            "usage": {"input_tokens": 400, "output_tokens": 200, "total_tokens": 600, "thinking_tokens": 50},
        },
    ]

    tel = compute_session_telemetry(entries, ["Atlas", "Nova", "Orion"])
    # Round 1 analysis max(30, 45) = 45; Round 2 analysis max(20) = 20 -> analysis = 65s
    assert tel["phases"]["analysis"]["duration_seconds"] == pytest.approx(65.0)
    assert tel["phases"]["analysis"]["total_tokens"] == 550
    assert tel["phases"]["analysis"]["entry_count"] == 3
    # Planning = 75s
    assert tel["phases"]["planning"]["duration_seconds"] == pytest.approx(75.0)
    assert tel["phases"]["planning"]["total_tokens"] == 600
    assert tel["phases"]["planning"]["thinking_tokens"] == 50
    # Playbook untouched
    assert tel["phases"]["playbook"]["duration_seconds"] == 0.0
    assert tel["phases"]["playbook"]["entry_count"] == 0
    # Total = 65 + 75 = 140s
    assert tel["total_duration_seconds"] == pytest.approx(140.0)
    assert tel["total_tokens"] == 1150

    md = render_session_bundle_markdown(
        session={
            "id": "s1",
            "title": "Test",
            "target_dir": "/repo",
            "task": "audit",
            "team": [{"codename": "Atlas"}],
            "status": "completed",
            "phase": "planning",
            "current_round": 1,
            "max_rounds": 3,
        },
        entries=[],
        notes=[],
        matrices={},
        report_artifact=None,
        plan_artifact=None,
        telemetry=tel,
    )
    assert "## Süre & Token Özeti" in md
    assert "2dk 20s" in md
    assert "Faz 1 (Analiz)" in md
    assert "1dk 05s" in md
    assert "Faz 2 (Planlama)" in md
    assert "1dk 15s" in md
    assert "Faz 3 (Proje Kiti)" not in md


async def test_health_endpoint_reports_package_version(tmp_path: Path) -> None:
    app = create_app(
        db_path=tmp_path / "health.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
            assert resp.status_code == 200
            data = resp.json()
            assert data["ok"] is True
            assert data["version"] == __version__
            assert __version__ == "1.0.0"


def test_render_session_bundle_markdown_includes_phase3_ids_and_sections() -> None:
    entries = [
        {
            "codename": "Atlas",
            "phase": "playbook",
            "round_number": 1,
            "round_type": "playbook_blind",
            "duration_seconds": 12.0,
            "success": True,
            "created_at": "2026-12-30T00:00:01Z",
            "payload": {
                "summary": "Kit önerisi",
                "checklists": [{"name": "Release Kapısı", "items": ["Testleri çalıştır"]}],
                "tech_stack": [
                    {
                        "name": "FastAPI",
                        "category": "backend",
                        "purpose": "REST & SSE API",
                        "version_or_constraint": ">=0.115",
                    }
                ],
                "project_workflows": [
                    {
                        "id": "WF-01",
                        "title": "Güvenli Dağıtım",
                        "when_to_use": "Her sürüm öncesi",
                        "steps": ["pytest çalıştır", "web build al"],
                    }
                ],
            },
        },
        {
            "codename": "Nova",
            "phase": "playbook",
            "round_number": 2,
            "round_type": "playbook_critique",
            "duration_seconds": 9.0,
            "success": True,
            "created_at": "2026-12-30T00:00:02Z",
            "payload": {
                "critiques": [
                    {
                        "target_agent": "Atlas",
                        "target_item_id": "WF-01",
                        "stance": "SUGGEST_REVISION",
                        "rationale": "Rollback adımı eklenmeli",
                    }
                ],
            },
        },
        {
            "codename": "Atlas",
            "phase": "playbook",
            "round_number": 3,
            "round_type": "playbook_revision",
            "duration_seconds": 8.0,
            "success": True,
            "created_at": "2026-12-30T00:00:03Z",
            "payload": {
                "responses": [
                    {
                        "from_agent": "Nova",
                        "item_id": "WF-01",
                        "resolution": "ACCEPTED",
                        "response": "Rollback adımı eklendi.",
                    }
                ],
                "ready_for_consensus": True,
            },
        },
    ]

    md = render_session_bundle_markdown(
        session={
            "id": "pb1",
            "title": "Playbook Test",
            "target_dir": "/repo",
            "task": "playbook",
            "team": [{"codename": "Atlas"}, {"codename": "Nova"}],
            "status": "completed",
            "phase": "playbook",
            "current_round": 3,
            "max_rounds": 3,
        },
        entries=entries,
        notes=[],
        matrices={},
        report_artifact=None,
        plan_artifact=None,
    )
    assert "**Kontrol Listeleri (1):**" in md
    assert "Release Kapısı" in md
    assert "**Teknoloji Listesi (1):**" in md
    assert "FastAPI" in md
    assert "**İş Akışları (1):**" in md
    assert "WF-01" in md
    assert "(`WF-01` · `SUGGEST_REVISION`)" in md
    assert "(`WF-01` · `ACCEPTED`)" in md
    assert "`None`" not in md


async def test_next_round_auto_runs_missing_round2_critique_before_revision(
    tmp_path: Path,
) -> None:
    db = BlackboardDB(tmp_path / "resume_r2.db")
    await db.init()
    session = await db.create_session(
        title="Resume R2",
        target_dir=str(tmp_path),
        task="audit",
        max_rounds=3,
    )
    sid = session["id"]
    for cn, prov in (("Atlas", "claude"), ("Nova", "codex"), ("Orion", "agy")):
        await db.add_entry(
            session_id=sid,
            phase="analysis",
            round_number=1,
            round_type="blind_review",
            codename=cn,
            provider=prov,
            model=None,
            success=True,
            payload={
                "summary": f"{cn} r1",
                "findings": [
                    {
                        "id": f"{cn.upper()}-01",
                        "title": "Sample bug",
                        "severity": "medium",
                        "category": "bug",
                        "description": "Desc",
                        "evidence": [
                            {
                                "file_path": "app.py",
                                "line_range": "1-2",
                                "snippet_or_symbol": "foo",
                            }
                        ],
                        "impact": "Impact",
                    }
                ],
                "open_questions": [],
            },
            error=None,
            duration_seconds=1.0,
        )
    await db.update_session_state(sid, phase="analysis", status="stopped", current_round=1)

    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: MockProvider(kind),
    )
    await orch.run_extra_revision_round(sid)

    entries = await db.list_entries(sid, phase="analysis")
    round_types = [e["round_type"] for e in entries]
    assert "cross_critique" in round_types
    assert "revision" in round_types
    first_critique_idx = round_types.index("cross_critique")
    first_revision_idx = round_types.index("revision")
    assert first_critique_idx < first_revision_idx
    assert await db.get_latest_artifact(sid, "analysis_report") is not None


async def test_restart_phase_clears_only_active_phase_and_preserves_prior_artifacts(
    tmp_path: Path,
) -> None:
    import asyncio

    app = create_app(
        db_path=tmp_path / "restart_phase.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            created = await client.post(
                "/api/sessions",
                json={
                    "title": "Restart Phase",
                    "target_dir": str(tmp_path),
                    "task": "audit",
                    "max_rounds": 3,
                },
            )
            sid = created.json()["session"]["id"]

            await client.post(f"/api/sessions/{sid}/start-analysis")
            for _ in range(40):
                d = (await client.get(f"/api/sessions/{sid}")).json()
                if d["session"]["status"] == "awaiting_approval":
                    break
                await asyncio.sleep(0.05)
            phase1_report_id = (await client.get(f"/api/sessions/{sid}")).json()["analysis_report"]["id"]
            phase1_entry_count = len(
                [e for e in (await client.get(f"/api/sessions/{sid}")).json()["entries"] if e["phase"] == "analysis"]
            )

            await client.post(f"/api/sessions/{sid}/start-planning")
            for _ in range(40):
                d = (await client.get(f"/api/sessions/{sid}")).json()
                if d["session"]["phase"] == "planning" and d["session"]["status"] == "completed":
                    break
                await asyncio.sleep(0.05)
            old_plan_id = (await client.get(f"/api/sessions/{sid}")).json()["implementation_plan"]["id"]

            rp = await client.post(f"/api/sessions/{sid}/restart-phase")
            assert rp.status_code == 202
            assert rp.json() == {"status": "restarted_phase", "phase": "planning"}

            for _ in range(40):
                d = (await client.get(f"/api/sessions/{sid}")).json()
                if (
                    d["session"]["phase"] == "planning"
                    and d["session"]["status"] == "completed"
                    and d["implementation_plan"] is not None
                    and d["implementation_plan"]["id"] != old_plan_id
                ):
                    break
                await asyncio.sleep(0.05)

            final = (await client.get(f"/api/sessions/{sid}")).json()
            assert final["analysis_report"]["id"] == phase1_report_id
            assert len([e for e in final["entries"] if e["phase"] == "analysis"]) == phase1_entry_count
            assert final["implementation_plan"]["id"] != old_plan_id
            assert final["session"]["status"] == "completed"


def test_codex_context_fill_pct_is_clamped_and_uses_last_turn_occupancy() -> None:
    from consensus.providers.codex import _parse_codex_usage

    ndjson = "\n".join([
        json.dumps({"type": "turn.completed", "usage": {"input_tokens": 350_000, "output_tokens": 2_000}}),
        json.dumps({"type": "turn.completed", "usage": {"input_tokens": 320_000, "output_tokens": 3_000}}),
        json.dumps({"type": "turn.completed", "usage": {"input_tokens": 260_000, "output_tokens": 4_000}}),
    ])
    usage = _parse_codex_usage(ndjson)
    assert usage is not None
    # Cumulative total stays accurate, while context_fill_pct uses last turn occupancy (260k / 400k = 65.0%)
    assert usage.total_tokens == 939_000
    assert usage.context_fill_pct == pytest.approx(65.0)

    over = json.dumps({"type": "turn.completed", "usage": {"input_tokens": 900_000, "output_tokens": 1_000}})
    usage_over = _parse_codex_usage(over)
    assert usage_over is not None
    assert usage_over.context_fill_pct == pytest.approx(100.0)


def test_prescan_skips_log_jsonl_data_and_html_placeholder_attributes(tmp_path: Path) -> None:
    from consensus.prescan import prescan_repository

    (tmp_path / "run.log").write_text("NotImplementedError TODO placeholder stub\n", encoding="utf-8")
    (tmp_path / "trace.jsonl").write_text('{"msg": "NotImplementedError placeholder"}\n', encoding="utf-8")
    (tmp_path / "config.json").write_text('{"label": "placeholder text"}\n', encoding="utf-8")
    (tmp_path / "Form.tsx").write_text('<input placeholder="Enter name" />\n', encoding="utf-8")
    (tmp_path / "app.py").write_text("val = 'placeholder'\n# TODO fix later\n", encoding="utf-8")

    summary = prescan_repository(tmp_path)
    assert summary["total_files"] == 3  # config.json, Form.tsx, app.py (.log & .jsonl skipped)
    assert ".log" not in summary["languages"]
    assert ".jsonl" not in summary["languages"]
    assert summary["summary_counts"]["not_implemented"] == 0
    assert summary["summary_counts"]["todo_fixme"] == 1
    assert summary["summary_counts"]["placeholder_mock"] == 1
    assert all(lead["file_path"] == "app.py" for lead in summary["leads"])


def test_consensus_matrix_resolves_accepted_suggestions_but_blocks_hard_disagree(
    tmp_path: Path,
) -> None:
    from consensus.orchestrator import compute_consensus_matrix

    entries = [
        {
            "codename": "Nova",
            "phase": "analysis",
            "round_number": 1,
            "round_type": "blind_review",
            "success": True,
            "payload": {
                "findings": [
                    {"id": "NOVA-01", "title": "Fix A", "severity": "high"},
                    {"id": "NOVA-02", "title": "Fix B", "severity": "medium"},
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
                    {"target_agent": "Nova", "target_finding_id": "NOVA-01", "stance": "PARTIALLY_AGREE"},
                    {"target_agent": "Nova", "target_finding_id": "NOVA-02", "stance": "DISAGREE"},
                ]
            },
        },
        {
            "codename": "Nova",
            "phase": "analysis",
            "round_number": 3,
            "round_type": "revision",
            "success": True,
            "payload": {
                "updated_findings": [
                    {"id": "NOVA-01", "title": "Fix A", "severity": "high"},
                    {"id": "NOVA-02", "title": "Fix B", "severity": "medium"},
                ],
                "responses": [
                    {"from_agent": "Atlas", "finding_id": "NOVA-01", "resolution": "REVISED"},
                    {"from_agent": "Atlas", "finding_id": "NOVA-02", "resolution": "DEFENDED_WITH_EVIDENCE"},
                ],
            },
        },
    ]
    mat = compute_consensus_matrix(entries, "analysis", ["Atlas", "Nova"])
    rows = {r["id"]: r for r in mat["rows"]}
    # PARTIALLY_AGREE addressed by REVISED -> updated to AGREE (row agreed!)
    assert rows["NOVA-01"]["stances"]["Atlas"] == "AGREE"
    assert mat["agreed_items"] == 1
    # DISAGREE is NEVER auto-cleared -> hard disagreement remains True
    assert rows["NOVA-02"]["stances"]["Atlas"] == "DISAGREE"

    orch = ConsensusOrchestrator(db=BlackboardDB(tmp_path / "gate.db"), event_bus=SessionEventBus())
    assert orch._has_hard_disagreements(entries, "analysis", ["Atlas", "Nova"]) is True


def test_telemetry_clamps_legacy_context_fill_and_claude_uses_last_assistant_turn() -> None:
    from consensus.providers.claude import _parse_claude_usage

    legacy_entries = [
        {
            "codename": "Nova",
            "phase": "analysis",
            "round_number": 1,
            "round_type": "blind_review",
            "duration_seconds": 10.0,
            "usage": {"input_tokens": 800_000, "output_tokens": 10_000, "total_tokens": 810_000, "context_fill_pct": 212.3},
        }
    ]
    tel = compute_session_telemetry(legacy_entries, ["Nova"])
    assert tel["agents"][0]["latest_context_fill_pct"] == pytest.approx(100.0)

    claude_ndjson = "\n".join([
        json.dumps({
            "type": "assistant",
            "message": {"usage": {"input_tokens": 10_000, "cache_read_input_tokens": 20_000, "cache_creation_input_tokens": 0}},
        }),
        json.dumps({
            "type": "assistant",
            "message": {"usage": {"input_tokens": 5_000, "cache_read_input_tokens": 35_000, "cache_creation_input_tokens": 0}},
        }),
        json.dumps({
            "type": "result",
            "usage": {"input_tokens": 100_000, "output_tokens": 2_000, "cache_read_input_tokens": 400_000, "cache_creation_input_tokens": 0},
            "modelUsage": {"claude-opus": {"contextWindow": 200_000}},
        }),
    ])
    cu = _parse_claude_usage(claude_ndjson)
    assert cu is not None
    # Cumulative total stays intact from result envelope (502,000),
    # while context_fill_pct uses last assistant turn prompt (40,000 / 200,000 = 20.0%)
    assert cu.total_tokens == 502_000
    assert cu.context_fill_pct == pytest.approx(20.0)


def test_codex_extracts_stdout_rate_limit_error_and_is_not_retried() -> None:
    from consensus.providers.codex import _extract_codex_error

    stdout = "\n".join([
        json.dumps({"type": "thread.started", "thread_id": "t1"}),
        json.dumps({"type": "turn.failed", "error": {"message": "You hit your 5-hour usage limit. Try again later."}}),
    ])
    err = _extract_codex_error(stdout, "")
    assert err.startswith("Limit doldu:")
    assert "usage limit" in err.lower()
    assert _is_retryable_empty_or_parse_error(
        RunResult(
            codename="Nova",
            provider="codex",
            model="gpt-6.3-astra",
            success=False,
            parsed_output=None,
            raw_stdout="",
            raw_stderr="",
            duration_seconds=2.0,
            error=f"codex exited with code 1: {err}",
        )
    ) is False


async def test_update_session_team_toggles_member_mid_session_without_losing_artifacts(
    tmp_path: Path,
) -> None:
    import asyncio

    app = create_app(
        db_path=tmp_path / "mid_team.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            created = await client.post(
                "/api/sessions",
                json={
                    "title": "Mid-Session Toggle",
                    "target_dir": str(tmp_path),
                    "task": "audit",
                    "max_rounds": 3,
                },
            )
            sid = created.json()["session"]["id"]

            await client.post(f"/api/sessions/{sid}/start-analysis")
            for _ in range(40):
                d = (await client.get(f"/api/sessions/{sid}")).json()
                if d["session"]["status"] == "awaiting_approval":
                    break
                await asyncio.sleep(0.05)

            report_id = d["analysis_report"]["id"]
            # Disable Nova mid-session
            next_team = [
                {**m, "enabled": m["codename"] != "Nova"}
                for m in d["session"]["team"]
            ]
            upd = await client.put(f"/api/sessions/{sid}/team", json={"team": next_team})
            assert upd.status_code == 200
            assert [m["codename"] for m in upd.json()["session"]["team"] if m["enabled"]] == ["Atlas", "Orion"]

            # Reject disabling all members
            none_enabled = [{**m, "enabled": False} for m in next_team]
            bad = await client.put(f"/api/sessions/{sid}/team", json={"team": none_enabled})
            assert bad.status_code == 400

            # Start Phase 2 with only Atlas + Orion, preserving Phase 1 report
            await client.post(f"/api/sessions/{sid}/start-planning")
            for _ in range(40):
                d2 = (await client.get(f"/api/sessions/{sid}")).json()
                if d2["session"]["phase"] == "planning" and d2["session"]["status"] == "completed":
                    break
                await asyncio.sleep(0.05)

            assert d2["analysis_report"]["id"] == report_id
            assert d2["implementation_plan"] is not None
            plan_agents = {e["codename"] for e in d2["entries"] if e["phase"] == "planning"}
            assert plan_agents == {"Atlas", "Orion"}


def test_audit_profiles_support_all_8_languages() -> None:
    from consensus.audit_profiles import SUPPORTED_LANGS, get_audit_profiles

    assert set(SUPPORTED_LANGS) == {"en", "tr", "fr", "de", "sv", "ru", "zh", "hi"}
    for lang in SUPPORTED_LANGS:
        profiles = get_audit_profiles(lang)
        assert len(profiles) == 5
        ids = {p["id"] for p in profiles}
        assert ids == {
            "full_deep_audit",
            "placeholder_completeness",
            "bug_root_cause",
            "security_architecture",
            "custom",
        }
        for p in profiles:
            assert p["label"].strip()
            assert p["description"].strip()
            if p["id"] != "custom":
                assert p["task"].strip()
    # Unknown code falls back to English
    assert get_audit_profiles("xx")[0]["label"] == get_audit_profiles("en")[0]["label"]


async def test_prompts_and_session_api_enforce_selected_language(tmp_path: Path) -> None:
    from consensus.prompts import LANGUAGE_NAMES, build_round1_system_prompt

    for code, display_name in LANGUAGE_NAMES.items():
        prompt = build_round1_system_prompt("Atlas", language=code)
        assert display_name in prompt
        assert "OUTPUT LANGUAGE:" in prompt
        for banned in ("claude", "codex", "openai", "anthropic", "gemini", "antigravity", "chatgpt"):
            assert banned not in prompt.lower()

    app = create_app(
        db_path=tmp_path / "lang.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            de_profiles = await client.get("/api/audit-profiles?lang=de")
            assert de_profiles.status_code == 200
            assert "Vollständiges Audit" in de_profiles.json()["profiles"][0]["label"]

            created = await client.post(
                "/api/sessions",
                json={
                    "title": "Deutsch Audit",
                    "target_dir": str(tmp_path),
                    "task": "Audit code",
                    "max_rounds": 3,
                    "language": "de",
                },
            )
            assert created.status_code == 201
            assert created.json()["session"]["language"] == "de"
