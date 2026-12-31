"""Tests for Phase 3 Collaborative Project Playbook (tasks, checklists, tech, workflows, rules, skills)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from consensus.api import create_app
from consensus.config import ProviderKind
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.orchestrator import ConsensusOrchestrator
from consensus.providers.base import AuthStatus, ModelProvider, RunRequest, RunResult
from consensus.schemas import (
    FinalProjectPlaybook,
    PlaybookRevisionOutput,
    PlaybookRound1Output,
    PlaybookRound2Output,
    SynthesisSignoffOutput,
    export_strict_json_schema,
)
from test_orchestrator import MockProvider


def _sample_task(tid: str) -> dict[str, Any]:
    return {
        "id": tid,
        "title": f"Task {tid}",
        "priority": "high",
        "phase_group": "Backend",
        "description": "Implement parameterized SQL queries.",
        "acceptance_criteria": ["Zero string interpolation in SQL"],
        "depends_on": [],
        "estimated_effort": "2h",
    }


def _sample_rule(rid: str) -> dict[str, Any]:
    return {
        "id": rid,
        "title": "No Raw SQL Formatting",
        "rule": "Always use bound SQL parameters.",
        "rationale": "Prevents SQL injection.",
        "enforcement": "pytest security test + code review",
    }


def _sample_workflow(wid: str) -> dict[str, Any]:
    return {
        "id": wid,
        "title": "DB Query Review Workflow",
        "when_to_use": "Before adding or modifying any SQL query",
        "steps": ["Check parameter placeholders", "Run pytest"],
    }


def _sample_skill(sid: str) -> dict[str, Any]:
    return {
        "id": sid,
        "slug": "safe-sql-audit",
        "name": "Safe SQL Audit",
        "trigger_when": "Editing database repositories",
        "purpose": "Ensure all SQL queries use parameterized placeholders.",
        "key_instructions": ["Scan for f-strings near execute()", "Verify tests cover injection input"],
        "skill_md_draft": "---\nname: safe-sql-audit\ndescription: Audit SQL queries\n---\n# Safe SQL Audit\n",
    }


class PlaybookMockProvider(ModelProvider):
    def __init__(
        self,
        kind: ProviderKind,
        *,
        reject_signoff_once_for: ProviderKind | None = None,
        captured_prompts: list[str] | None = None,
    ) -> None:
        self.provider_kind = kind
        self._delegate = MockProvider(kind)
        self._reject_for = reject_signoff_once_for
        self._rejected = False
        self._captured = captured_prompts if captured_prompts is not None else []

    async def check_auth(self) -> AuthStatus:
        return await self._delegate.check_auth()

    async def run(self, request: RunRequest) -> RunResult:
        cn = request.persona.codename
        prefix = cn.upper()
        schema = request.output_schema
        peers = [c for c in ("Atlas", "Nova", "Orion") if c != cn]
        self._captured.append(f"[{cn}] {request.user_prompt}")

        if schema is PlaybookRound1Output:
            payload: dict[str, Any] = {
                "summary": f"{cn} playbook proposal",
                "task_list": [_sample_task(f"{prefix}-T1")],
                "checklists": [{"name": "Pre-Dev", "items": ["Run pytest baseline"]}],
                "tech_stack": [
                    {
                        "name": "aiosqlite",
                        "category": "Database",
                        "purpose": "Async SQLite",
                        "version_or_constraint": ">=0.20",
                        "rationale": "Already used in repo",
                    }
                ],
                "project_workflows": [_sample_workflow(f"{prefix}-W1")],
                "project_rules": [_sample_rule(f"{prefix}-R1")],
                "recommended_skills": [_sample_skill(f"{prefix}-SK1")],
            }
        elif schema is PlaybookRound2Output:
            payload = {
                "critiques": [
                    {
                        "target_agent": peer,
                        "target_item_id": f"{peer.upper()}-T1",
                        "stance": "AGREE",
                        "rationale": "Well scoped.",
                        "suggested_change": "",
                    }
                    for peer in peers
                ],
                "missing_tasks": [],
                "missing_rules": [],
                "missing_skills": [],
            }
        elif schema is PlaybookRevisionOutput:
            payload = {
                "responses": [
                    {
                        "from_agent": peer,
                        "item_id": f"{prefix}-T1",
                        "resolution": "ACCEPTED",
                        "response": "Agreed.",
                    }
                    for peer in peers
                ],
                "updated_task_list": [_sample_task(f"{prefix}-T1")],
                "updated_checklists": [{"name": "QA", "items": ["Verify all tests pass"]}],
                "updated_tech_stack": [],
                "updated_workflows": [_sample_workflow(f"{prefix}-W1")],
                "updated_rules": [_sample_rule(f"{prefix}-R1")],
                "updated_skills": [_sample_skill(f"{prefix}-SK1")],
                "ready_for_consensus": True,
                "unresolved_items": [],
            }
        elif schema is FinalProjectPlaybook:
            payload = {
                "summary": "Consolidated project playbook agreed by all.",
                "task_list": [_sample_task("T-01")],
                "checklists": [{"name": "Release", "items": ["Run pytest", "Build web UI"]}],
                "tech_stack": [
                    {
                        "name": "FastAPI",
                        "category": "Backend",
                        "purpose": "REST & SSE API",
                        "version_or_constraint": ">=0.115",
                        "rationale": "High performance async API",
                    }
                ],
                "project_workflows": [_sample_workflow("W-01")],
                "project_rules": [_sample_rule("R-01")],
                "recommended_skills": [_sample_skill("SK-01")],
                "agreed_by": ["Atlas", "Nova", "Orion"],
            }
        elif schema is SynthesisSignoffOutput:
            if self.provider_kind == self._reject_for and not self._rejected:
                self._rejected = True
                return RunResult(
                    codename=cn,
                    provider=self.provider_kind,
                    model=request.persona.model,
                    success=True,
                    parsed_output={
                        "approved": False,
                        "revision_requests": ["Add explicit rollback verification to Release checklist."],
                        "praise_or_confirmed_points": [],
                        "summary": "Needs rollback checklist item.",
                    },
                    raw_stdout="",
                    raw_stderr="",
                    duration_seconds=0.01,
                )
            return RunResult(
                codename=cn,
                provider=self.provider_kind,
                model=request.persona.model,
                success=True,
                parsed_output={
                    "approved": True,
                    "revision_requests": [],
                    "praise_or_confirmed_points": ["Playbook complete."],
                    "summary": f"{cn} approved playbook.",
                },
                raw_stdout="",
                raw_stderr="",
                duration_seconds=0.01,
            )
        else:
            return await self._delegate.run(request)

        return RunResult(
            codename=cn,
            provider=self.provider_kind,
            model=request.persona.model,
            success=True,
            parsed_output=payload,
            raw_stdout="",
            raw_stderr="",
            duration_seconds=0.01,
        )


def test_playbook_schemas_export_strict() -> None:
    for cls in (
        PlaybookRound1Output,
        PlaybookRound2Output,
        PlaybookRevisionOutput,
        FinalProjectPlaybook,
    ):
        schema = export_strict_json_schema(cls)
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"].keys())


async def test_phase3_playbook_consensus_and_mandatory_signoff_revision(tmp_path: Path) -> None:
    captured: list[str] = []
    providers = {
        k: PlaybookMockProvider(
            k,
            reject_signoff_once_for="agy",
            captured_prompts=captured,
        )
        for k in ("claude", "codex", "agy")
    }
    app = create_app(
        db_path=tmp_path / "playbook.db",
        provider_factory=lambda kind: providers[kind],
        web_dist_dir=tmp_path / "no_dist",
    )

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            created = await client.post(
                "/api/sessions",
                json={"title": "Playbook E2E", "target_dir": str(tmp_path), "task": "Full audit", "max_rounds": 3},
            )
            sid = created.json()["session"]["id"]

            # Phase 1
            await client.post(f"/api/sessions/{sid}/start-analysis")
            for _ in range(50):
                if (await client.get(f"/api/sessions/{sid}")).json()["session"]["status"] == "awaiting_approval":
                    break
                await asyncio.sleep(0.05)

            # Phase 2
            await client.post(f"/api/sessions/{sid}/start-planning")
            for _ in range(50):
                d = (await client.get(f"/api/sessions/{sid}")).json()
                if d["session"]["phase"] == "planning" and d["session"]["status"] == "completed":
                    break
                await asyncio.sleep(0.05)

            # Phase 3 Playbook (includes mandatory sign-off rejection + revision + re-approval!)
            pb_start = await client.post(f"/api/sessions/{sid}/start-playbook")
            assert pb_start.status_code == 202
            for _ in range(60):
                d = (await client.get(f"/api/sessions/{sid}")).json()
                if d["session"]["phase"] == "playbook" and d["session"]["status"] == "completed":
                    break
                await asyncio.sleep(0.05)

            detail = (await client.get(f"/api/sessions/{sid}")).json()
            assert detail["session"]["phase"] == "playbook"
            assert detail["session"]["status"] == "completed"
            assert detail["project_playbook"] is not None
            assert detail["consensus_matrix"]["playbook"]["total_items"] >= 3

            # Confirm Orion's revision request was passed back to Atlas on synthesis attempt 2
            assert any(
                p.startswith("[Atlas]") and "Add explicit rollback verification to Release checklist." in p
                for p in captured
            )

            # Export endpoints & bundle include project_playbook
            pb_md = await client.get(f"/api/sessions/{sid}/export/project_playbook?format=md")
            assert pb_md.status_code == 200
            assert "Proje Kiti" in pb_md.text
            assert "safe-sql-audit" in pb_md.text
            assert "No Raw SQL Formatting" in pb_md.text

            bundle_md = await client.get(f"/api/sessions/{sid}/export/bundle?format=md")
            assert bundle_md.status_code == 200
            assert "Proje Kiti Uzlaşı Matrisi" in bundle_md.text
            assert "safe-sql-audit" in bundle_md.text

            bundle_json = await client.get(f"/api/sessions/{sid}/export/bundle?format=json")
            assert bundle_json.status_code == 200
            assert bundle_json.json()["project_playbook"] is not None
