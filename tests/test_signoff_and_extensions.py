"""Tests for mandatory unanimous peer sign-off, scribe choice, single-agent retry, and report diff."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from consensus.api import create_app
from consensus.config import ProviderKind
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.git_diff import compare_analysis_reports
from consensus.orchestrator import ConsensusOrchestrator
from consensus.providers.base import AuthStatus, ModelProvider, RunRequest, RunResult
from consensus.schemas import ConsensusReport, Round1Output, SynthesisSignoffOutput
from test_orchestrator import MockProvider, _sample_evidence, _sample_finding


class RevisionRequestingSignoffProvider(ModelProvider):
    """Requests a revision on the first sign-off attempt, then approves (or always rejects)."""

    def __init__(
        self,
        kind: ProviderKind,
        *,
        reject_provider: ProviderKind,
        reject_times: int,
        captured_prompts: list[str],
    ) -> None:
        self.provider_kind = kind
        self._reject_provider = reject_provider
        self._reject_times = reject_times
        self._attempts = 0
        self._captured = captured_prompts
        self._delegate = MockProvider(kind)

    async def check_auth(self) -> AuthStatus:
        return await self._delegate.check_auth()

    async def run(self, request: RunRequest) -> RunResult:
        self._captured.append(f"[{request.persona.codename}] {request.user_prompt}")
        if request.output_schema is SynthesisSignoffOutput and self.provider_kind == self._reject_provider:
            self._attempts += 1
            if self._attempts <= self._reject_times:
                return RunResult(
                    codename=request.persona.codename,
                    provider=self.provider_kind,
                    model=request.persona.model,
                    success=True,
                    parsed_output={
                        "approved": False,
                        "revision_requests": ["Add concrete SQL line numbers to C-01."],
                        "praise_or_confirmed_points": [],
                        "summary": "Revision needed before sign-off.",
                    },
                    raw_stdout="",
                    raw_stderr="",
                    duration_seconds=0.01,
                )
        return await self._delegate.run(request)


async def test_mandatory_signoff_revision_loop_and_preferred_scribe(tmp_path: Path) -> None:
    captured: list[str] = []
    providers: dict[ProviderKind, RevisionRequestingSignoffProvider] = {
        k: RevisionRequestingSignoffProvider(
            k,
            reject_provider="agy",
            reject_times=1,
            captured_prompts=captured,
        )
        for k in ("claude", "codex", "agy")
    }
    db = BlackboardDB(db_path=tmp_path / "signoff_ok.db")
    await db.init()
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: providers[kind],
    )

    session = await db.create_session(
        title="Signoff Revision Loop",
        target_dir=str(tmp_path),
        task="Ensure every peer approves synthesized report",
        max_rounds=3,
    )
    await db.add_entry(
        session_id=session["id"],
        phase="analysis",
        round_number=1,
        round_type="blind_review",
        codename="Atlas",
        provider="claude",
        model="m1",
        success=True,
        payload={"summary": "ok", "findings": [_sample_finding("ATLAS-01")], "open_questions": []},
        error=None,
        duration_seconds=0.1,
    )

    artifact = await orch.synthesize_analysis_report(session["id"], preferred_scribe="Nova")
    assert artifact is not None
    assert (await db.get_session(session["id"]))["status"] == "awaiting_approval"

    # Attempt 2 prompt to Nova MUST contain Orion's revision request!
    assert any(
        prompt.startswith("[Nova]") and "Add concrete SQL line numbers to C-01." in prompt
        for prompt in captured
    )
    signoff_entries = [
        e for e in await db.list_entries(session["id"]) if e["round_type"] == "report_signoff"
    ]
    # 2 attempts * 2 peers (Atlas + Orion while Nova is scribe) = 4 signoff entries
    assert len(signoff_entries) == 4


async def test_signoff_deadlocks_when_peer_never_approves(tmp_path: Path) -> None:
    captured: list[str] = []
    providers: dict[ProviderKind, RevisionRequestingSignoffProvider] = {
        k: RevisionRequestingSignoffProvider(
            k,
            reject_provider="agy",
            reject_times=10,
            captured_prompts=captured,
        )
        for k in ("claude", "codex", "agy")
    }
    db = BlackboardDB(db_path=tmp_path / "signoff_fail.db")
    await db.init()
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: providers[kind],
    )
    session = await db.create_session(
        title="Signoff Deadlock",
        target_dir=str(tmp_path),
        task="Ensure unapproved synthesis is NOT saved",
        max_rounds=3,
    )

    with pytest.raises(RuntimeError, match="oybirliğini alamadı"):
        await orch.synthesize_analysis_report(session["id"])

    assert (await db.get_session(session["id"]))["status"] == "deadlock_review"
    assert await db.get_latest_artifact(session["id"], "analysis_report") is None


async def test_retry_single_failed_agent_entry(tmp_path: Path) -> None:
    db = BlackboardDB(db_path=tmp_path / "retry.db")
    await db.init()
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: MockProvider(kind),
    )
    session = await db.create_session(
        title="Retry Failed Agent",
        target_dir=str(tmp_path),
        task="Retry single failed entry",
        max_rounds=3,
    )
    failed = await db.add_entry(
        session_id=session["id"],
        phase="analysis",
        round_number=1,
        round_type="blind_review",
        codename="Orion",
        provider="agy",
        model="gemini-4-neon-medium",
        success=False,
        payload=None,
        error="WinError 206",
        duration_seconds=0.1,
    )

    retried = await orch.retry_failed_agent(session["id"], failed["id"])
    assert retried["success"] is True
    assert retried["codename"] == "Orion"
    assert retried["round_type"] == "blind_review"


def test_compare_analysis_reports_detects_resolved_persisting_new() -> None:
    prev = {
        "agreed_findings": [
            {
                "id": "C-01",
                "title": "SQL injection in user lookup",
                "severity": "high",
                "category": "security",
                "evidence": _sample_evidence(),
            },
            {
                "id": "C-02",
                "title": "Legacy unused helper module",
                "severity": "low",
                "category": "maintainability",
                "evidence": [{"file_path": "old.py", "line_range": "1-10", "snippet_or_symbol": "foo"}],
            },
        ]
    }
    curr = {
        "agreed_findings": [
            {
                "id": "C-01",
                "title": "SQL injection in user lookup",
                "severity": "high",
                "category": "security",
                "evidence": _sample_evidence(),
            },
            {
                "id": "C-02",
                "title": "Hardcoded dummy fallback token",
                "severity": "medium",
                "category": "placeholder_mock",
                "evidence": [{"file_path": "auth.py", "line_range": "5-8", "snippet_or_symbol": "TOKEN"}],
            },
        ]
    }
    diff = compare_analysis_reports(curr, prev)
    assert diff["counts"] == {"resolved": 1, "persisting": 1, "new": 1}
    assert diff["resolved"][0]["title"] == "Legacy unused helper module"
    assert diff["new"][0]["title"] == "Hardcoded dummy fallback token"


async def test_compare_and_recent_folders_endpoints(tmp_path: Path) -> None:
    app = create_app(
        db_path=tmp_path / "ext_api.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            c1 = await client.post(
                "/api/sessions",
                json={"title": "Run 1", "target_dir": str(tmp_path), "task": "t1", "max_rounds": 3},
            )
            c2 = await client.post(
                "/api/sessions",
                json={"title": "Run 2", "target_dir": str(tmp_path), "task": "t2", "max_rounds": 3},
            )
            sid2 = c2.json()["session"]["id"]

            recent = await client.get("/api/fs/recent-folders")
            assert recent.status_code == 200
            assert str(tmp_path.resolve()) in recent.json()["folders"]

            comp = await client.get(f"/api/sessions/{sid2}/compare")
            assert comp.status_code == 200
            assert "git_diff" in comp.json()
            assert comp.json()["has_previous"] is False
            assert c1.status_code == 201
