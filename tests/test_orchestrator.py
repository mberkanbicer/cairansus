"""End-to-end orchestrator tests using deterministic mocked CLI providers."""

from __future__ import annotations

from pathlib import Path

from consensus.config import DEFAULT_TEAM, ProviderKind
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.orchestrator import ConsensusOrchestrator, compute_consensus_matrix
from consensus.providers.base import AuthStatus, ModelProvider, RunRequest, RunResult
from consensus.schemas import (
    ConsensusReport,
    DisagreementResolutionOutput,
    FinalImplementationPlan,
    PlanRevisionOutput,
    PlanRound1Output,
    PlanRound2Output,
    RevisionOutput,
    Round1Output,
    Round2Output,
    SynthesisSignoffOutput,
)


def _sample_evidence() -> list[dict]:
    return [{"file_path": "app.py", "line_range": "10-12", "snippet_or_symbol": "find_user_by_name"}]


def _sample_finding(fid: str) -> dict:
    return {
        "id": fid,
        "title": f"Finding {fid}",
        "severity": "high",
        "category": "security",
        "description": "Parameterized queries missing.",
        "evidence": _sample_evidence(),
        "impact": "SQL injection risk.",
    }


def _sample_step(sid: str, order: int = 1) -> dict:
    return {
        "id": sid,
        "order": order,
        "title": f"Step {sid}",
        "target_files": ["app.py"],
        "rationale": "Fix SQL injection.",
        "exact_changes": "Use ? placeholder.",
        "dependencies": [],
        "verification": "Run pytest.",
        "rollback_note": "git revert commit.",
    }


class MockProvider(ModelProvider):
    def __init__(
        self,
        kind: ProviderKind,
        *,
        ready_for_consensus: bool = True,
        captured_prompts: list[str] | None = None,
    ) -> None:
        self.provider_kind = kind
        self._ready = ready_for_consensus
        self._captured = captured_prompts if captured_prompts is not None else []

    async def check_auth(self) -> AuthStatus:
        return AuthStatus(
            provider=self.provider_kind,
            binary_path=f"/mock/{self.provider_kind}",
            authenticated=True,
            detail="mock ok",
        )

    async def run(self, request: RunRequest) -> RunResult:
        cn = request.persona.codename
        prefix = cn.upper()
        self._captured.append(f"{request.system_prompt}\n{request.user_prompt}")
        schema = request.output_schema

        if schema is Round1Output:
            payload = {
                "summary": f"{cn} blind summary",
                "findings": [_sample_finding(f"{prefix}-01")],
                "open_questions": [],
            }
        elif schema is Round2Output:
            peer_codenames = [p.codename for p in DEFAULT_TEAM if p.codename != cn]
            payload = {
                "critiques": [
                    {
                        "target_agent": peer,
                        "target_finding_id": f"{peer.upper()}-01",
                        "stance": "AGREE",
                        "rationale": f"{cn} verified {peer}'s claim.",
                        "evidence": _sample_evidence(),
                    }
                    for peer in peer_codenames
                ],
                "newly_discovered_findings": [],
            }
        elif schema is RevisionOutput:
            peer_codenames = [p.codename for p in DEFAULT_TEAM if p.codename != cn]
            payload = {
                "responses": [
                    {
                        "from_agent": peer,
                        "finding_id": f"{prefix}-01",
                        "resolution": "ACCEPTED",
                        "response": "Confirmed.",
                        "evidence": _sample_evidence(),
                    }
                    for peer in peer_codenames
                ],
                "updated_findings": [_sample_finding(f"{prefix}-01")],
                "ready_for_consensus": self._ready,
                "unresolved_items": [] if self._ready else ["Severity disagreement"],
            }
        elif schema is ConsensusReport:
            payload = {
                "executive_summary": "All three members agree on SQL injection.",
                "agreed_findings": [
                    {
                        **_sample_finding("C-01"),
                        "agreed_by": ["Atlas", "Nova", "Orion"],
                        "source_finding_ids": ["ATLAS-01", "NOVA-01", "ORION-01"],
                    }
                ],
                "unresolved_disagreements": [],
                "open_questions": [],
                "contributing_agents": ["Atlas", "Nova", "Orion"],
            }
        elif schema is PlanRound1Output:
            payload = {
                "summary": f"{cn} plan proposal",
                "steps": [_sample_step(f"{prefix}-P1")],
                "risks": ["Low risk"],
                "verification_strategy": "pytest",
            }
        elif schema is PlanRound2Output:
            peer_codenames = [p.codename for p in DEFAULT_TEAM if p.codename != cn]
            payload = {
                "critiques": [
                    {
                        "target_agent": peer,
                        "target_step_id": f"{peer.upper()}-P1",
                        "stance": "AGREE",
                        "rationale": "Solid step.",
                        "suggested_change": "",
                    }
                    for peer in peer_codenames
                ],
                "missing_steps": [],
            }
        elif schema is PlanRevisionOutput:
            peer_codenames = [p.codename for p in DEFAULT_TEAM if p.codename != cn]
            payload = {
                "responses": [
                    {
                        "from_agent": peer,
                        "step_id": f"{prefix}-P1",
                        "resolution": "ACCEPTED",
                        "response": "Looks good.",
                    }
                    for peer in peer_codenames
                ],
                "updated_steps": [_sample_step(f"{prefix}-P1")],
                "ready_for_consensus": self._ready,
                "unresolved_items": [] if self._ready else ["Ordering issue"],
            }
        elif schema is FinalImplementationPlan:
            payload = {
                "summary": "Agreed implementation plan.",
                "steps": [_sample_step("S-01", 1)],
                "risks_and_mitigations": ["Back up db before migrating."],
                "verification_checklist": ["Run pytest"],
                "rollback_plan": "Revert git commit.",
                "agreed_by": ["Atlas", "Nova", "Orion"],
            }
        elif schema is DisagreementResolutionOutput:
            payload = {
                "resolutions": [
                    {
                        "topic_id": "ATLAS-01",
                        "topic_title": "Finding ATLAS-01",
                        "conflicting_positions_summary": "Minor severity difference.",
                        "hybrid_alternatives": [
                            {
                                "label": "Hibrit A",
                                "description": "Combine parameterized SQL with strict validation.",
                                "pros": ["Fixes root cause"],
                                "cons": ["Small refactor"],
                                "recommended": True,
                            },
                            {
                                "label": "Alternatif B",
                                "description": "Validation only.",
                                "pros": ["Minimal diff"],
                                "cons": ["Incomplete fix"],
                                "recommended": False,
                            },
                        ],
                        "recommended_synthesis": "Apply Hibrit A.",
                        "rationale": "Eliminates injection completely.",
                    }
                ],
                "ready_for_consensus": self._ready,
                "remaining_blockers": [] if self._ready else ["Still blocked"],
            }
        elif schema is SynthesisSignoffOutput:
            payload = {
                "approved": True,
                "revision_requests": [],
                "praise_or_confirmed_points": ["Accurate and complete."],
                "summary": f"{cn} approved draft.",
            }
        else:
            raise AssertionError(f"Unexpected schema: {schema}")

        return RunResult(
            codename=cn,
            provider=self.provider_kind,
            model=request.persona.model,
            success=True,
            parsed_output=payload,
            raw_stdout="",
            raw_stderr="",
            duration_seconds=0.05,
        )


async def test_full_phase1_and_phase2_consensus_flow(tmp_path: Path) -> None:
    db = BlackboardDB(tmp_path / "consensus.db")
    await db.init()
    bus = SessionEventBus()
    captured: list[str] = []

    orchestrator = ConsensusOrchestrator(
        db=db,
        event_bus=bus,
        provider_factory=lambda kind: MockProvider(kind, captured_prompts=captured),
    )

    session = await db.create_session(
        title="Mock Review",
        target_dir=str(tmp_path),
        task="Inspect SQL queries",
        max_rounds=3,
    )
    sid = session["id"]
    await db.add_user_note(session_id=sid, phase="analysis", round_number=0, content="Check app.py carefully")

    await orchestrator.run_analysis_cycle(sid)
    updated = await db.get_session(sid)
    assert updated is not None
    assert updated["status"] == "awaiting_approval"
    report = await db.get_latest_artifact(sid, "analysis_report")
    assert report is not None
    assert "Ortak Analiz Raporu" in report["markdown"]
    assert "ATLAS-01" in report["markdown"]

    # Ensure steering note reached prompts and no provider/brand names leaked
    assert any("Check app.py carefully" in p for p in captured)
    for prompt in captured:
        low = prompt.lower()
        for brand in ("claude", "codex", "chatgpt", "openai", "anthropic", "antigravity", "gemini"):
            assert brand not in low

    # Check consensus matrix calculation
    entries = await db.list_entries(sid, phase="analysis")
    matrix = compute_consensus_matrix(entries, "analysis", ["Atlas", "Nova", "Orion"])
    assert matrix["total_items"] == 3
    assert matrix["agreed_items"] == 3

    # Phase 2: Planning loop
    await orchestrator.run_planning_cycle(sid)
    done = await db.get_session(sid)
    assert done is not None
    assert done["phase"] == "planning"
    assert done["status"] == "completed"
    plan = await db.get_latest_artifact(sid, "implementation_plan")
    assert plan is not None
    assert "Adım Adım Uygulama Planı" in plan["markdown"]


async def test_deadlock_breaker_stops_at_max_rounds(tmp_path: Path) -> None:
    db = BlackboardDB(tmp_path / "deadlock.db")
    await db.init()
    bus = SessionEventBus()

    orchestrator = ConsensusOrchestrator(
        db=db,
        event_bus=bus,
        provider_factory=lambda kind: MockProvider(kind, ready_for_consensus=False),
    )

    session = await db.create_session(
        title="Deadlock Test",
        target_dir=str(tmp_path),
        task="Debate architecture",
        max_rounds=3,
    )
    await orchestrator.run_analysis_cycle(session["id"])
    updated = await db.get_session(session["id"])
    assert updated is not None
    assert updated["status"] == "deadlock_review"
    assert updated["current_round"] == 3
    assert await db.get_latest_artifact(session["id"], "analysis_report") is None
