"""Regression tests for fresh audit root-cause fixes and new capabilities."""

from __future__ import annotations

import asyncio
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from consensus.api import create_app
from consensus.config import ProviderKind
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.orchestrator import ConsensusOrchestrator
from consensus.providers.base import AuthStatus, ModelProvider, RunRequest, RunResult
from consensus.schemas import ConsensusReport
from test_orchestrator import MockProvider


class FailingScribeMockProvider(ModelProvider):
    """Fails synthesis for a specific provider to verify automatic scribe fallback."""

    def __init__(self, kind: ProviderKind, fail_synthesis_for: set[ProviderKind]) -> None:
        self.provider_kind = kind
        self._fail_synthesis_for = fail_synthesis_for
        self._delegate = MockProvider(kind)

    async def check_auth(self) -> AuthStatus:
        return await self._delegate.check_auth()

    async def run(self, request: RunRequest) -> RunResult:
        if (
            request.output_schema is ConsensusReport
            and self.provider_kind in self._fail_synthesis_for
        ):
            return RunResult(
                codename=request.persona.codename,
                provider=self.provider_kind,
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                error="Simulated synthesis timeout",
                duration_seconds=0.05,
            )
        return await self._delegate.run(request)


async def test_sqlite_wal_mode_enabled(tmp_path: Path) -> None:
    db = BlackboardDB(db_path=tmp_path / "wal.db")
    await db.init()
    conn = await db._connect()
    try:
        cursor = await conn.execute("PRAGMA journal_mode;")
        row = await cursor.fetchone()
        assert row is not None
        assert str(row[0]).lower() == "wal"

        cursor = await conn.execute("PRAGMA busy_timeout;")
        timeout_row = await cursor.fetchone()
        assert timeout_row is not None
        assert int(timeout_row[0]) >= 5000
    finally:
        await conn.close()


async def test_unanimous_consensus_requires_all_agents_succeed(tmp_path: Path) -> None:
    db = BlackboardDB(db_path=tmp_path / "consensus.db")
    await db.init()
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: MockProvider(kind),
    )

    entries_with_failure = [
        {"success": True, "payload": {"ready_for_consensus": True, "unresolved_items": []}},
        {"success": True, "payload": {"ready_for_consensus": True, "unresolved_items": []}},
        {"success": False, "payload": None},
    ]
    assert orch._check_unanimous_consensus(entries_with_failure) is False
    assert orch._check_unanimous_consensus([]) is False
    assert orch._check_unanimous_consensus(entries_with_failure[:2]) is True


async def test_round4_receives_peer_latest_revisions_without_provider_leaks(tmp_path: Path) -> None:
    captured: list[str] = []
    db = BlackboardDB(db_path=tmp_path / "multiround.db")
    await db.init()
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: MockProvider(
            kind,
            ready_for_consensus=False,
            captured_prompts=captured,
        ),
    )

    session = await db.create_session(
        title="Multi-round Peer Awareness",
        target_dir=str(tmp_path),
        task="Inspect peer awareness across rounds",
        max_rounds=4,
    )
    await orch.run_analysis_cycle(session["id"])

    round4_prompts = [p for p in captured if "Discussion round: 4" in p]
    assert len(round4_prompts) == 3

    for prompt in round4_prompts:
        assert "Latest peer revisions, defenses, newly discovered items, and hybrid proposals" in prompt
        assert "latest_revision" in prompt
        assert "Severity disagreement" in prompt
        # Neutral codename guarantee: real provider/vendor names must never leak
        lower = prompt.lower()
        for forbidden in ("claude", "anthropic", "codex", "openai", "chatgpt", "gemini", "antigravity", "gpt-"):
            assert forbidden not in lower, f"Leaked '{forbidden}' into Round 4 prompt"


async def test_synthesis_falls_back_to_next_healthy_scribe(tmp_path: Path) -> None:
    db = BlackboardDB(db_path=tmp_path / "fallback.db")
    await db.init()
    orch = ConsensusOrchestrator(
        db=db,
        event_bus=SessionEventBus(),
        provider_factory=lambda kind: FailingScribeMockProvider(
            kind,
            fail_synthesis_for={"claude"},
        ),
    )
    session = await db.create_session(
        title="Fallback Scribe Test",
        target_dir=str(tmp_path),
        task="Verify fallback scribe when team[0] fails",
        max_rounds=3,
    )
    await orch.run_analysis_cycle(session["id"])

    updated = await db.get_session(session["id"])
    assert updated is not None
    assert updated["status"] == "awaiting_approval"
    report = await db.get_latest_artifact(session["id"], "analysis_report")
    assert report is not None
    assert report["payload"]["agreed_findings"][0]["id"] == "C-01"


async def test_export_bundle_and_reset_quota_baseline_endpoints(tmp_path: Path) -> None:
    db_path = tmp_path / "bundle_api.db"
    app = create_app(
        db_path=db_path,
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )

    async with app.router.lifespan_context(app):
        # Seed quota rows with non-zero deltas directly in DB
        db = BlackboardDB(db_path=db_path)
        await db.upsert_quota(
            {
                "provider": "claude",
                "five_hour_remaining_pct": 80.0,
                "five_hour_resets_at": "2026-12-30T03:00:00+00:00",
                "weekly_remaining_pct": 65.0,
                "weekly_resets_at": "2027-01-05T00:00:00+00:00",
                "source": "mock",
            }
        )
        await db.upsert_quota(
            {
                "provider": "claude",
                "five_hour_remaining_pct": 72.0,
                "five_hour_resets_at": "2026-12-30T03:00:00+00:00",
                "weekly_remaining_pct": 60.0,
                "weekly_resets_at": "2027-01-05T00:00:00+00:00",
                "source": "mock",
            }
        )

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            before = await db.list_quotas()
            assert before["claude"]["five_hour_delta"] == -8.0
            assert before["claude"]["weekly_delta"] == -5.0

            reset_resp = await client.post("/api/providers/quotas/reset-baseline")
            assert reset_resp.status_code == 200
            claude_q = reset_resp.json()["quotas"]["claude"]
            assert claude_q["five_hour_delta"] == 0.0
            assert claude_q["weekly_delta"] == 0.0

            created = await client.post(
                "/api/sessions",
                json={
                    "title": "Bundle Export Session",
                    "target_dir": str(tmp_path),
                    "task": "Verify full session audit bundle export",
                    "max_rounds": 3,
                },
            )
            assert created.status_code == 201
            sid = created.json()["session"]["id"]
            await client.post(f"/api/sessions/{sid}/notes", json={"content": "User decision note."})
            await client.post(f"/api/sessions/{sid}/start-analysis")
            for _ in range(40):
                detail = await client.get(f"/api/sessions/{sid}")
                if detail.json()["session"]["status"] == "awaiting_approval":
                    break
                await asyncio.sleep(0.05)

            md_bundle = await client.get(f"/api/sessions/{sid}/export/bundle?format=md")
            assert md_bundle.status_code == 200
            assert "Cairensus Tam Oturum Arşivi" in md_bundle.text
            assert "Analiz Uzlaşı Matrisi" in md_bundle.text
            assert "Kronolojik Tartışma Kaydı" in md_bundle.text
            assert "User decision note." in md_bundle.text
            assert "Ortak Analiz Raporu" in md_bundle.text

            json_bundle = await client.get(f"/api/sessions/{sid}/export/bundle?format=json")
            assert json_bundle.status_code == 200
            payload = json_bundle.json()
            assert payload["session"]["id"] == sid
            assert len(payload["entries"]) == 12  # 3 agents * 3 rounds + 1 synthesis + 2 peer sign-off entries
            assert payload["analysis_report"] is not None
            assert "telemetry" in payload
