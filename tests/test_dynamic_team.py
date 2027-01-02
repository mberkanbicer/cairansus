"""Tests for dynamic team size, active/passive toggling, custom CLI, and API-key providers."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
from httpx import ASGITransport, AsyncClient

from consensus.api import create_app
from consensus.config import AgentPersona, ProviderKind
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.orchestrator import ConsensusOrchestrator
from consensus.providers.api_provider import ApiModelProvider
from consensus.providers.base import AuthStatus, ModelProvider, RunRequest, RunResult
from consensus.providers.custom_cli import CustomCliProvider
from consensus.schemas import (
    ConsensusReport,
    FinalImplementationPlan,
    PlanRevisionOutput,
    PlanRound1Output,
    PlanRound2Output,
    RevisionOutput,
    Round1Output,
    Round2Output,
    SynthesisSignoffOutput,
)
from test_orchestrator import _sample_evidence, _sample_finding, _sample_step


class DynamicMockProvider(ModelProvider):
    """Flexible mock provider that adapts dynamically to any team codename list."""

    def __init__(self, kind: ProviderKind, all_codenames: list[str]) -> None:
        self.provider_kind = kind
        self._all_codenames = all_codenames

    async def check_auth(self, persona: AgentPersona | None = None) -> AuthStatus:
        return AuthStatus(
            provider=self.provider_kind,
            binary_path="/mock",
            authenticated=True,
            detail=f"mock ok ({self.provider_kind})",
        )

    async def run(self, request: RunRequest) -> RunResult:
        cn = request.persona.codename
        prefix = cn.upper().replace("-", "_")
        peers = [c for c in self._all_codenames if c != cn]
        schema = request.output_schema

        if schema is Round1Output:
            payload: dict[str, Any] = {
                "summary": f"{cn} blind summary",
                "findings": [_sample_finding(f"{prefix}-01")],
                "open_questions": [],
            }
        elif schema is Round2Output:
            payload = {
                "critiques": [
                    {
                        "target_agent": peer,
                        "target_finding_id": f"{peer.upper().replace('-', '_')}-01",
                        "stance": "AGREE",
                        "rationale": f"{cn} verified {peer}.",
                        "evidence": _sample_evidence(),
                    }
                    for peer in peers
                ],
                "newly_discovered_findings": [],
            }
        elif schema is RevisionOutput:
            payload = {
                "responses": [
                    {
                        "from_agent": peer,
                        "finding_id": f"{prefix}-01",
                        "resolution": "ACCEPTED",
                        "response": "Confirmed.",
                        "evidence": _sample_evidence(),
                    }
                    for peer in peers
                ],
                "updated_findings": [_sample_finding(f"{prefix}-01")],
                "ready_for_consensus": True,
                "unresolved_items": [],
            }
        elif schema is ConsensusReport:
            payload = {
                "executive_summary": "Dynamic team agreed.",
                "agreed_findings": [
                    {
                        "id": "C-01",
                        "title": "Agreed finding",
                        "severity": "high",
                        "category": "security",
                        "description": "Fixed finding.",
                        "evidence": _sample_evidence(),
                        "impact": "High.",
                        "source_finding_ids": [f"{c.upper().replace('-', '_')}-01" for c in self._all_codenames],
                        "agreed_by": list(self._all_codenames),
                    }
                ],
                "unresolved_disagreements": [],
                "open_questions": [],
                "contributing_agents": list(self._all_codenames),
            }
        elif schema is PlanRound1Output:
            payload = {"summary": f"{cn} plan", "steps": [_sample_step(f"{prefix}-P1")]}
        elif schema is PlanRound2Output:
            payload = {
                "critiques": [
                    {
                        "target_agent": peer,
                        "target_step_id": f"{peer.upper().replace('-', '_')}-P1",
                        "stance": "AGREE",
                        "rationale": "Looks solid.",
                        "evidence": _sample_evidence(),
                    }
                    for peer in peers
                ],
                "missing_steps": [],
            }
        elif schema is PlanRevisionOutput:
            payload = {
                "responses": [
                    {
                        "from_agent": peer,
                        "step_id": f"{prefix}-P1",
                        "resolution": "ACCEPTED",
                        "response": "Agreed.",
                        "evidence": _sample_evidence(),
                    }
                    for peer in peers
                ],
                "updated_steps": [_sample_step(f"{prefix}-P1")],
                "ready_for_consensus": True,
                "unresolved_items": [],
            }
        elif schema is FinalImplementationPlan:
            payload = {
                "summary": "Final dynamic plan.",
                "steps": [_sample_step("S-01")],
                "risks_and_mitigations": [],
                "verification_checklist": ["Run pytest"],
                "rollback_plan": "git revert",
                "agreed_by": list(self._all_codenames),
            }
        elif schema is SynthesisSignoffOutput:
            payload = {
                "approved": True,
                "revision_requests": [],
                "praise_or_confirmed_points": ["Confirmed."],
                "summary": f"{cn} signed off.",
            }
        else:
            raise AssertionError(f"Unexpected schema: {schema}")

        return RunResult(
            codename=cn,
            provider=self.provider_kind,
            model=request.persona.model,
            success=True,
            parsed_output=payload,
            raw_stdout=json.dumps(payload),
            raw_stderr="",
            duration_seconds=0.01,
        )


async def test_active_passive_two_of_three_team(tmp_path: Path) -> None:
    db = BlackboardDB(db_path=tmp_path / "two_active.db")
    await db.init()
    team = [
        AgentPersona(codename="Atlas", provider="claude", model="m1", enabled=True),
        AgentPersona(codename="Nova", provider="codex", model="m2", enabled=True),
        AgentPersona(codename="Orion", provider="agy", model="m3", enabled=False),
    ]
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: DynamicMockProvider(kind, ["Atlas", "Nova"]),
    )
    session = await db.create_session(
        title="2 Active 1 Passive",
        target_dir=str(tmp_path),
        task="Run with 2 active members",
        max_rounds=3,
        team=team,
    )
    await orch.run_analysis_cycle(session["id"])
    entries = await db.list_entries(session["id"], phase="analysis")
    assert len(entries) == 8  # 2 agents * 3 rounds + 1 synthesis + 1 peer sign-off entry
    assert {e["codename"] for e in entries} == {"Atlas", "Nova"}
    updated = await db.get_session(session["id"])
    assert updated is not None and updated["status"] == "awaiting_approval"


async def test_four_member_expanded_team(tmp_path: Path) -> None:
    db = BlackboardDB(db_path=tmp_path / "four.db")
    await db.init()
    names = ["Atlas", "Nova", "Orion", "Vega"]
    team = [
        AgentPersona(codename="Atlas", provider="claude", model="m1", enabled=True),
        AgentPersona(codename="Nova", provider="codex", model="m2", enabled=True),
        AgentPersona(codename="Orion", provider="agy", model="m3", enabled=True),
        AgentPersona(codename="Vega", provider="openai_api", model="gpt-4.1", enabled=True),
    ]
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: DynamicMockProvider(kind, names),
    )
    session = await db.create_session(
        title="4-Member Team",
        target_dir=str(tmp_path),
        task="Run with 4 active members",
        max_rounds=3,
        team=team,
    )
    await orch.run_analysis_cycle(session["id"])
    entries = await db.list_entries(session["id"], phase="analysis")
    assert len(entries) == 16  # 4 agents * 3 rounds + 1 synthesis + 3 peer sign-off entries
    assert {e["codename"] for e in entries} == set(names)
    updated = await db.get_session(session["id"])
    assert updated is not None and updated["status"] == "awaiting_approval"


async def test_solo_one_member_team_skips_cross_critique(tmp_path: Path) -> None:
    db = BlackboardDB(db_path=tmp_path / "solo.db")
    await db.init()
    team = [
        AgentPersona(codename="Solo", provider="claude", model="m1", enabled=True),
        AgentPersona(codename="Off", provider="codex", model="m2", enabled=False),
    ]
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: DynamicMockProvider(kind, ["Solo"]),
    )
    session = await db.create_session(
        title="Solo Team",
        target_dir=str(tmp_path),
        task="Run solo review",
        max_rounds=3,
        team=team,
    )
    await orch.run_analysis_cycle(session["id"])
    entries = await db.list_entries(session["id"], phase="analysis")
    assert [e["round_type"] for e in entries] == ["blind_review", "synthesis"]
    assert await db.get_latest_artifact(session["id"], "analysis_report") is not None

    await orch.run_planning_cycle(session["id"])
    plan_entries = await db.list_entries(session["id"], phase="planning")
    assert [e["round_type"] for e in plan_entries] == ["plan_blind", "synthesis"]
    assert await db.get_latest_artifact(session["id"], "implementation_plan") is not None


async def test_custom_cli_provider_stdin_mode(tmp_path: Path) -> None:
    sample_output = {
        "summary": "Custom CLI ok",
        "findings": [_sample_finding("CLI-01")],
        "open_questions": [],
    }
    script = tmp_path / "fake_cli.py"
    script.write_text(
        f"import json, sys\n_ = sys.stdin.read()\nprint(json.dumps({sample_output!r}))\n",
        encoding="utf-8",
    )

    provider = CustomCliProvider()
    persona = AgentPersona(
        codename="CLI-1",
        provider="custom_cli",
        model="local",
        cli_command=sys.executable,
        cli_args=[str(script)],
    )
    auth = await provider.check_auth(persona)
    assert auth.authenticated is True

    result = await provider.run(
        RunRequest(
            persona=persona,
            target_dir=tmp_path,
            system_prompt="sys",
            user_prompt="usr",
            output_schema=Round1Output,
            timeout_seconds=15,
        )
    )
    assert result.success is True
    assert result.parsed_output is not None
    assert result.parsed_output["findings"][0]["id"] == "CLI-01"


async def test_api_provider_tool_calling_loop_openai_anthropic_gemini(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print('hello')\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("secret doc\n", encoding="utf-8")
    final_obj = {
        "summary": "API analysis complete",
        "findings": [_sample_finding("API-01")],
        "open_questions": [],
    }

    async def _openai_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        if len(body["messages"]) == 2:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {"name": "list_files", "arguments": "{}"},
                                    }
                                ],
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                },
            )
        tool_msg = body["messages"][-1]["content"]
        assert "app.py" in tool_msg
        assert "README.md" not in tool_msg
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"role": "assistant", "content": json.dumps(final_obj)}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 15},
            },
        )

    async def _anthropic_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        if len(body["messages"]) == 1:
            return httpx.Response(
                200,
                json={
                    "content": [
                        {"type": "tool_use", "id": "tu_1", "name": "list_files", "input": {}}
                    ],
                    "usage": {"input_tokens": 12, "output_tokens": 6},
                },
            )
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": json.dumps(final_obj)}],
                "usage": {"input_tokens": 18, "output_tokens": 14},
            },
        )

    async def _gemini_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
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
                "candidates": [
                    {"content": {"role": "model", "parts": [{"text": json.dumps(final_obj)}]}}
                ],
                "usageMetadata": {"promptTokenCount": 15, "candidatesTokenCount": 11, "totalTokenCount": 26},
            },
        )

    async def _secret(_id: str) -> str | None:
        return "sk-test-secret-value"

    for kind, handler in (
        ("openai_api", _openai_handler),
        ("anthropic_api", _anthropic_handler),
        ("gemini_api", _gemini_handler),
    ):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            prov = ApiModelProvider(kind, secret_resolver=_secret, http_client=client)  # type: ignore[arg-type]
            persona = AgentPersona(
                codename="API-1",
                provider=kind,  # type: ignore[arg-type]
                model="test-model",
                api_key_id="k1",
            )
            res = await prov.run(
                RunRequest(
                    persona=persona,
                    target_dir=tmp_path,
                    system_prompt="sys",
                    user_prompt="usr",
                    output_schema=Round1Output,
                    timeout_seconds=15,
                )
            )
            assert res.success is True, f"{kind} failed: {res.error}"
            assert res.parsed_output is not None
            assert res.parsed_output["findings"][0]["id"] == "API-01"
            assert res.usage is not None
            assert res.usage.num_turns == 2
            assert res.usage.total_tokens > 0


async def test_team_and_api_key_endpoints_mask_secrets(tmp_path: Path) -> None:
    app = create_app(
        db_path=tmp_path / "team_api.db",
        provider_factory=lambda kind: DynamicMockProvider(kind, ["Atlas", "Nova"]),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Create API key and ensure raw secret never leaks in responses
            secret_val = "sk-live-SUPERSECRET9876"
            k_resp = await client.post("/api/keys", json={"label": "My Key", "secret": secret_val})
            assert k_resp.status_code == 201
            assert secret_val not in k_resp.text
            key_obj = k_resp.json()["key"]
            assert key_obj["masked"] == "sk-l...9876"

            list_resp = await client.get("/api/keys")
            assert list_resp.status_code == 200
            assert secret_val not in list_resp.text

            # Reject team with zero enabled members
            bad = await client.put(
                "/api/team",
                json={
                    "team": [
                        {"codename": "A", "provider": "claude", "enabled": False},
                    ]
                },
            )
            assert bad.status_code == 400

            # Save expanded custom team with active/passive toggle and API key reference
            new_team = [
                {"codename": "Atlas", "provider": "claude", "model": "claude-opus-5-6", "enabled": True},
                {"codename": "Nova", "provider": "codex", "model": "gpt-6.3-astra", "enabled": False},
                {
                    "codename": "Deep",
                    "provider": "openai_api",
                    "model": "gpt-4.1",
                    "api_key_id": key_obj["id"],
                    "enabled": True,
                },
            ]
            save_resp = await client.put("/api/team", json={"team": new_team})
            assert save_resp.status_code == 200
            got = await client.get("/api/team")
            assert len(got.json()["team"]) == 3
            assert got.json()["team"][1]["enabled"] is False
            assert got.json()["team"][2]["api_key_id"] == key_obj["id"]

            # Test member endpoint
            test_resp = await client.post("/api/team/test-member", json=new_team[2])
            assert test_resp.status_code == 200
            assert test_resp.json()["authenticated"] is True

            # Delete key
            del_resp = await client.delete(f"/api/keys/{key_obj['id']}")
            assert del_resp.status_code == 200
            assert (await client.get("/api/keys")).json()["keys"] == []


async def test_session_detail_and_bundle_exclude_passive_members_and_login_guard(tmp_path: Path) -> None:
    app = create_app(
        db_path=tmp_path / "wiring.db",
        provider_factory=lambda kind: DynamicMockProvider(kind, ["Atlas", "Nova"]),
        web_dist_dir=tmp_path / "no_dist",
    )
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Unsupported interactive login returns 400 (not 500 KeyError)
            bad_login = await client.post("/api/providers/custom_cli/login")
            assert bad_login.status_code == 400

            team = [
                {"codename": "Atlas", "provider": "claude", "model": "m1", "enabled": True},
                {"codename": "Nova", "provider": "codex", "model": "m2", "enabled": True},
                {"codename": "Orion", "provider": "agy", "model": "m3", "enabled": False},
            ]
            created = await client.post(
                "/api/sessions",
                json={
                    "title": "Passive Filter Check",
                    "target_dir": str(tmp_path),
                    "task": "Verify passive member excluded from matrix and telemetry",
                    "max_rounds": 3,
                    "team": team,
                },
            )
            assert created.status_code == 201
            sid = created.json()["session"]["id"]

            detail = (await client.get(f"/api/sessions/{sid}")).json()
            assert detail["consensus_matrix"]["analysis"]["codenames"] == ["Atlas", "Nova"]
            assert [a["codename"] for a in detail["telemetry"]["agents"]] == ["Atlas", "Nova"]

            bundle = (await client.get(f"/api/sessions/{sid}/export/bundle?format=json")).json()
            assert bundle["consensus_matrix"]["analysis"]["codenames"] == ["Atlas", "Nova"]
            assert [a["codename"] for a in bundle["telemetry"]["agents"]] == ["Atlas", "Nova"]


async def test_custom_cli_long_prompt_falls_back_to_stdin_on_windows(tmp_path: Path) -> None:
    sample_output = {
        "summary": "Long prompt stdin fallback ok",
        "findings": [_sample_finding("CLI-LONG-01")],
        "open_questions": [],
    }
    script = tmp_path / "echo_stdin_cli.py"
    script.write_text(
        f"import json, sys\ndata = sys.stdin.read()\nassert len(data) > 24000, f'expected stdin, got {{len(data)}}'\nprint(json.dumps({sample_output!r}))\n",
        encoding="utf-8",
    )

    provider = CustomCliProvider()
    persona = AgentPersona(
        codename="CLI-L",
        provider="custom_cli",
        model="local",
        cli_command=sys.executable,
        cli_args=[str(script), "-p", "{prompt}"],
    )
    events: list[str] = []

    async def _on_prog(ev: Any) -> None:
        events.append(ev.summary)

    res = await provider.run(
        RunRequest(
            persona=persona,
            target_dir=tmp_path,
            system_prompt="sys",
            user_prompt="x" * 26_000,
            output_schema=Round1Output,
            timeout_seconds=15,
            on_progress=_on_prog,
        )
    )
    assert res.success is True, f"Expected stdin fallback success, got error: {res.error}"
    assert res.parsed_output is not None
    assert res.parsed_output["findings"][0]["id"] == "CLI-LONG-01"
    if sys.platform == "win32":
        assert any("stdin" in msg.lower() for msg in events)

