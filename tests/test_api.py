"""FastAPI REST & export endpoint tests using httpx.AsyncClient."""

from __future__ import annotations

import asyncio
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from consensus.api import create_app
from test_orchestrator import MockProvider


async def test_api_session_lifecycle_and_export(tmp_path: Path) -> None:
    app = create_app(
        db_path=tmp_path / "api.db",
        provider_factory=lambda kind: MockProvider(kind),
        web_dist_dir=tmp_path / "no_dist",
    )

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/api/health")
            assert health.status_code == 200
            assert health.json()["ok"] is True

            providers = await client.get("/api/providers/status")
            assert providers.status_code == 200
            assert len(providers.json()["providers"]) == 3

            created = await client.post(
                "/api/sessions",
                json={
                    "title": "API Test Session",
                    "target_dir": str(tmp_path),
                    "task": "Review sample code",
                    "max_rounds": 3,
                },
            )
            assert created.status_code == 201
            sid = created.json()["session"]["id"]

            note = await client.post(
                f"/api/sessions/{sid}/notes",
                json={"content": "Focus on security first."},
            )
            assert note.status_code == 201

            start = await client.post(f"/api/sessions/{sid}/start-analysis")
            assert start.status_code == 202

            # Poll briefly until background mock task finishes
            for _ in range(40):
                detail = await client.get(f"/api/sessions/{sid}")
                if detail.json()["session"]["status"] == "awaiting_approval":
                    break
                await asyncio.sleep(0.05)

            detail_data = (await client.get(f"/api/sessions/{sid}")).json()
            assert detail_data["session"]["status"] == "awaiting_approval"
            assert detail_data["analysis_report"] is not None

            md_export = await client.get(f"/api/sessions/{sid}/export/analysis_report?format=md")
            assert md_export.status_code == 200
            assert "Ortak Analiz Raporu" in md_export.text

            json_export = await client.get(f"/api/sessions/{sid}/export/analysis_report?format=json")
            assert json_export.status_code == 200
            assert json_export.json()["agreed_findings"][0]["id"] == "C-01"

            # Phase 2 planning with open question answer
            plan_start = await client.post(
                f"/api/sessions/{sid}/start-planning",
                json={
                    "open_question_answers": [
                        {"question": "Are usernames sanitized upstream?", "answer": "Hayır, endpoint doğrudan alıyor."}
                    ],
                    "extra_guidance": "Mevcut API imzasını koruyun.",
                },
            )
            assert plan_start.status_code == 202
            for _ in range(40):
                detail = await client.get(f"/api/sessions/{sid}")
                if detail.json()["session"]["status"] == "completed":
                    break
                await asyncio.sleep(0.05)

            notes_after_plan = (await client.get(f"/api/sessions/{sid}")).json()["user_notes"]
            assert any("Açık Soru Yanıtı" in n["content"] and "endpoint doğrudan alıyor" in n["content"] for n in notes_after_plan)
            assert any("Mevcut API imzasını koruyun." in n["content"] for n in notes_after_plan)

            # Disagreement resolution / hybrid alternative synthesis round
            resolve_resp = await client.post(f"/api/sessions/{sid}/resolve-disagreements")
            assert resolve_resp.status_code == 202
            for _ in range(40):
                detail = await client.get(f"/api/sessions/{sid}")
                if not detail.json()["is_running"] and any(
                    e["round_type"] == "disagreement_resolution" for e in detail.json()["entries"]
                ):
                    break
                await asyncio.sleep(0.05)
            assert any(
                e["round_type"] == "disagreement_resolution"
                for e in (await client.get(f"/api/sessions/{sid}")).json()["entries"]
            )

            plan_export = await client.get(f"/api/sessions/{sid}/export/implementation_plan?format=md")
            assert plan_export.status_code == 200
            assert "Adım Adım Uygulama Planı" in plan_export.text

            # Clear resets entries, notes, artifacts, phase, round, status
            cleared = await client.post(f"/api/sessions/{sid}/clear")
            assert cleared.status_code == 200
            assert cleared.json()["session"]["status"] == "idle"
            assert cleared.json()["session"]["current_round"] == 0

            after_clear = (await client.get(f"/api/sessions/{sid}")).json()
            assert after_clear["entries"] == []
            assert after_clear["user_notes"] == []
            assert after_clear["analysis_report"] is None

            # Restart runs fresh from Round 1
            restarted = await client.post(f"/api/sessions/{sid}/restart")
            assert restarted.status_code == 202
            for _ in range(40):
                detail = await client.get(f"/api/sessions/{sid}")
                if detail.json()["session"]["status"] == "awaiting_approval":
                    break
                await asyncio.sleep(0.05)
            assert (await client.get(f"/api/sessions/{sid}")).json()["analysis_report"] is not None

            # Stop endpoint works cleanly even when idle
            stopped = await client.post(f"/api/sessions/{sid}/stop")
            assert stopped.status_code == 200
            assert stopped.json()["status"] == "stopped"

            deleted = await client.delete(f"/api/sessions/{sid}")
            assert deleted.status_code == 200


async def test_db_init_recovers_stale_running_sessions(tmp_path: Path) -> None:
    from consensus.db import BlackboardDB

    db_file = tmp_path / "stale.db"
    db = BlackboardDB(db_file)
    await db.init()
    s = await db.create_session(title="Stale", target_dir=str(tmp_path), task="Check")
    await db.update_session_state(s["id"], status="running", current_round=1)

    # Simulate restart
    db2 = BlackboardDB(db_file)
    await db2.init()
    recovered = await db2.get_session(s["id"])
    assert recovered is not None
    assert recovered["status"] == "stopped"

    # Quota baseline & delta calculation
    first = await db2.upsert_quota(
        {
            "provider": "agy",
            "five_hour_remaining_pct": 80.0,
            "five_hour_resets_at": "2026-12-30T00:00:00Z",
            "weekly_remaining_pct": 90.0,
            "weekly_resets_at": "2027-01-03T00:00:00Z",
            "source": "agy_usage",
        }
    )
    assert first["five_hour_delta"] == 0.0
    second = await db2.upsert_quota(
        {
            "provider": "agy",
            "five_hour_remaining_pct": 75.0,
            "five_hour_resets_at": "2026-12-30T00:00:00Z",
            "weekly_remaining_pct": 88.0,
            "weekly_resets_at": "2027-01-03T00:00:00Z",
            "source": "agy_usage",
        }
    )
    assert second["five_hour_delta"] == -5.0
    assert second["weekly_delta"] == -2.0
