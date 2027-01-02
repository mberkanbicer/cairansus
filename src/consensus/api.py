"""FastAPI REST & SSE backend for the Consensus Web UI."""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from consensus import __version__
from consensus.audit_profiles import SUPPORTED_LANGS, get_audit_profiles
from consensus.cli_discovery import discover_installed_clis
from consensus.config import (
    DEFAULT_TEAM,
    AgentPersona,
    BUILTIN_CLI_PROVIDERS,
    ProviderKind,
    find_provider_bin,
    get_active_team,
)
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.git_diff import compare_analysis_reports, get_git_diff_summary
from consensus.orchestrator import (
    ConsensusOrchestrator,
    ProviderFactory,
    compute_consensus_matrix,
    compute_session_telemetry,
)
from consensus.prescan import prescan_repository
from consensus.providers import get_provider
from consensus.renderers import render_session_bundle_markdown

DEFAULT_MODEL_HINTS: dict[ProviderKind, list[str]] = {
    "claude": ["claude-opus-5-6", "opus", "sonnet", "haiku"],
    "codex": ["gpt-6.3-astra", "gpt-5-codex", "o3", "gpt-4.1"],
    "agy": [
        "gemini-4-neon-medium",
        "gemini-4-neon-high",
        "gemini-4-neon-low",
        "gemini-4-neon-xhigh",
        "gemini-4-carbon-medium",
        "gemini-4-hydrogen-medium",
        "gemini-2.5-pro",
    ],
}

_OPEN_QUESTION_NOTE_TEMPLATES: dict[str, str] = {
    "tr": "Açık Soru Yanıtı — Soru: {q} | Yanıt: {a}",
    "en": "Open Question Answer — Q: {q} | A: {a}",
    "fr": "Réponse Question Ouverte — Q : {q} | R : {a}",
    "de": "Antwort auf offene Frage — F: {q} | A: {a}",
    "sv": "Svar på öppen fråga — F: {q} | S: {a}",
    "ru": "Ответ на открытый вопрос — В: {q} | О: {a}",
    "zh": "开放问题回答 — 问题：{q} | 回答：{a}",
    "hi": "खुले प्रश्न का उत्तर — प्रश्न: {q} | उत्तर: {a}",
}

_NON_RETRYABLE_ROUND_TYPES = frozenset({
    "synthesis",
    "report_signoff",
    "plan_signoff",
    "playbook_signoff",
})

PROVIDER_LABELS: dict[ProviderKind, str] = {
    "claude": "Claude Subscription",
    "codex": "ChatGPT Subscription",
    "agy": "Antigravity Subscription",
}

LOGIN_ARGS: dict[ProviderKind, list[str]] = {
    "claude": ["auth", "login"],
    "codex": ["login"],
    "agy": ["login"],
}


class CreateSessionRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    target_dir: str = Field(..., min_length=1)
    task: str = Field(..., min_length=1)
    max_rounds: int = Field(default=3, ge=3, le=8)
    team: list[AgentPersona] | None = None
    allowed_extra_dirs: list[str] = Field(default_factory=list)
    language: str = Field(default="tr")


class UpdateTeamRequest(BaseModel):
    team: list[AgentPersona] = Field(..., min_length=1)


class CreateApiKeyRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    secret: str = Field(..., min_length=1, max_length=2000)


class AddNoteRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


class OpenQuestionAnswer(BaseModel):
    question: str = Field(..., min_length=1)
    answer: str = Field(..., min_length=1)


class StartPlanningRequest(BaseModel):
    open_question_answers: list[OpenQuestionAnswer] = Field(default_factory=list)
    extra_guidance: str | None = None


class SynthesizeRequest(BaseModel):
    scribe_codename: str | None = None


def _resolve_web_dist(web_dist_dir: Path | None) -> Path | None:
    if web_dist_dir is not None:
        return web_dist_dir
    candidates = [
        Path(__file__).resolve().parents[2] / "web" / "dist",
        Path(__file__).resolve().parent / "web_dist",
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "web" / "dist")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def _pick_local_folder() -> str | None:
    """Open a native local folder picker dialog and return the chosen path or None."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost", True)
            selected = filedialog.askdirectory(title="İncelenecek Proje Klasörünü Seçin")
            return str(Path(selected).resolve()) if selected else None
        finally:
            root.destroy()
    except Exception:
        if sys.platform != "win32":
            return None
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$d.Description = 'İncelenecek Proje Klasörünü Seçin'; "
            "$d.ShowNewFolderButton = $false; "
            "if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.SelectedPath }"
        )
        try:
            proc = subprocess.run(
                ["powershell.exe", "-NoProfile", "-STA", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
            path = proc.stdout.strip()
            return str(Path(path).resolve()) if path else None
        except Exception:
            return None


def _active_session_codenames(session: dict[str, Any]) -> list[str]:
    active = [p["codename"] for p in session["team"] if p.get("enabled", True)]
    return active if active else [p["codename"] for p in session["team"]]


def _launch_login_terminal(provider: ProviderKind) -> str:
    if provider not in LOGIN_ARGS:
        raise HTTPException(
            status_code=400,
            detail=f"{provider} için etkileşimli CLI oturum açma desteklenmiyor.",
        )
    binary = find_provider_bin(provider)
    if not binary:
        raise HTTPException(status_code=404, detail=f"{provider} CLI ikili dosyası bulunamadı.")

    args = LOGIN_ARGS[provider]
    if sys.platform == "win32":
        if binary.lower().endswith((".cmd", ".bat")):
            cmd = ["cmd.exe", "/k", binary, *args]
        elif binary.lower().endswith(".ps1"):
            cmd = [
                "powershell.exe",
                "-NoExit",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                binary,
                *args,
            ]
        else:
            cmd = [binary, *args]
        creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        subprocess.Popen(cmd, creationflags=creationflags)
    else:
        subprocess.Popen([binary, *args])
    return f"{provider} giriş terminali açıldı."


def create_app(
    db_path: Path | None = None,
    provider_factory: ProviderFactory | None = None,
    web_dist_dir: Path | None = None,
) -> FastAPI:
    db = BlackboardDB(db_path=db_path)

    def _default_provider_factory(kind: ProviderKind):
        return get_provider(kind, secret_resolver=db.get_api_key_secret)

    resolved_factory = provider_factory or _default_provider_factory
    event_bus = SessionEventBus()
    orchestrator = ConsensusOrchestrator(
        db=db,
        event_bus=event_bus,
        provider_factory=resolved_factory,
    )
    running_tasks: dict[str, asyncio.Task[Any]] = {}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await db.open()
        await db.init()
        try:
            yield
        finally:
            for task in list(running_tasks.values()):
                task.cancel()
            if running_tasks:
                await asyncio.gather(*running_tasks.values(), return_exceptions=True)
            await db.close()

    app = FastAPI(
        title="Cairensus API",
        version=__version__,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def _optional_bearer_auth(request: Request, call_next):
        expected = os.environ.get("CAIRENSUS_API_TOKEN", "").strip()
        if expected and request.url.path.startswith("/api/") and request.url.path != "/api/health":
            auth_hdr = request.headers.get("authorization", "")
            provided = (
                auth_hdr[7:].strip()
                if auth_hdr.lower().startswith("bearer ")
                else request.query_params.get("token", "").strip()
            )
            if not provided or not hmac.compare_digest(provided, expected):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Missing or invalid Bearer API token."},
                )
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _spawn(session_id: str, coro_factory) -> None:
        existing = running_tasks.get(session_id)
        if existing and not existing.done():
            raise HTTPException(
                status_code=409,
                detail="Bu oturumda zaten devam eden bir işlem var.",
            )
        orchestrator.reset_pause_state(session_id)

        async def _runner() -> None:
            try:
                await coro_factory()
            except Exception:
                # Orchestrator already records state and publishes an error event.
                pass
            finally:
                running_tasks.pop(session_id, None)

        running_tasks[session_id] = asyncio.create_task(_runner())

    async def _stop_task(session_id: str) -> None:
        existing = running_tasks.pop(session_id, None)
        if existing and not existing.done():
            existing.cancel()
            try:
                await asyncio.wait_for(asyncio.gather(existing, return_exceptions=True), timeout=5.0)
            except asyncio.TimeoutError:
                pass
        await orchestrator.mark_stopped(session_id)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__}

    def _validate_team_roster(team: list[AgentPersona]) -> None:
        if not team:
            raise HTTPException(
                status_code=400,
                detail="Ekip listesi boş olamaz.",
            )
        codenames = [p.codename.strip() for p in team]
        if any(not c for c in codenames) or len(set(c.lower() for c in codenames)) != len(codenames):
            raise HTTPException(
                status_code=400,
                detail="Her ekip üyesinin benzersiz ve boş olmayan bir kod adı olmalıdır.",
            )
        if not get_active_team(team):
            raise HTTPException(
                status_code=400,
                detail="En az bir aktif ekip üyesi seçili olmalıdır.",
            )

    @app.get("/api/providers/status")
    async def providers_status() -> dict[str, Any]:
        builtin_personas = [p for p in DEFAULT_TEAM if p.provider in BUILTIN_CLI_PROVIDERS]
        providers_instances = [resolved_factory(p.provider) for p in builtin_personas]
        statuses, fetched_quotas = await asyncio.gather(
            asyncio.gather(*(inst.check_auth() for inst in providers_instances)),
            asyncio.gather(*(inst.fetch_quota() for inst in providers_instances), return_exceptions=True),
        )
        for q in fetched_quotas:
            if q is not None and not isinstance(q, Exception):
                await db.upsert_quota(q.model_dump(mode="json"))
        saved_quotas = await db.list_quotas()
        items = []
        for persona, status in zip(builtin_personas, statuses):
            items.append({
                "provider": status.provider,
                "label": PROVIDER_LABELS[status.provider],
                "default_codename": persona.codename,
                "binary_path": status.binary_path,
                "authenticated": status.authenticated,
                "detail": status.detail,
                "model_hints": DEFAULT_MODEL_HINTS[status.provider],
                "quota": saved_quotas.get(status.provider),
            })
        return {"providers": items}

    @app.get("/api/team")
    async def get_team() -> dict[str, Any]:
        return {"team": await db.get_default_team()}

    @app.put("/api/team")
    async def update_team(req: UpdateTeamRequest) -> dict[str, Any]:
        _validate_team_roster(req.team)
        saved = await db.save_default_team(req.team)
        return {"team": saved}

    @app.post("/api/team/test-member")
    async def test_team_member(member: AgentPersona) -> dict[str, Any]:
        inst = resolved_factory(member.provider)
        try:
            status = await inst.check_auth(member)
        except Exception as exc:
            return {"authenticated": False, "detail": str(exc), "binary_path": None}
        return {
            "authenticated": status.authenticated,
            "detail": status.detail,
            "binary_path": status.binary_path,
        }

    @app.get("/api/keys")
    async def list_api_keys() -> dict[str, Any]:
        return {"keys": await db.list_api_keys()}

    @app.post("/api/keys", status_code=201)
    async def create_api_key(req: CreateApiKeyRequest) -> dict[str, Any]:
        key = await db.save_api_key(label=req.label, secret=req.secret)
        return {"key": key}

    @app.delete("/api/keys/{key_id}")
    async def delete_api_key(key_id: str) -> dict[str, bool]:
        deleted = await db.delete_api_key(key_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="API anahtarı bulunamadı.")
        return {"deleted": True}

    @app.post("/api/providers/{provider}/login")
    async def provider_login(provider: ProviderKind) -> dict[str, str]:
        message = _launch_login_terminal(provider)
        return {"provider": provider, "message": message}

    @app.post("/api/providers/quotas/reset-baseline")
    async def reset_quota_baselines() -> dict[str, Any]:
        quotas = await db.reset_quota_baselines()
        return {"quotas": quotas}

    @app.get("/api/providers/discover-clis")
    async def discover_clis(lang: str = Query(default="tr")) -> dict[str, Any]:
        clis = await asyncio.to_thread(discover_installed_clis, lang)
        return {"clis": clis}

    @app.get("/api/audit-profiles")
    async def get_audit_profiles_endpoint(
        lang: str = Query(default="tr"),
    ) -> dict[str, Any]:
        return {"profiles": get_audit_profiles(lang)}

    @app.post("/api/fs/pick-folder")
    async def pick_folder() -> dict[str, Any]:
        selected = await asyncio.to_thread(_pick_local_folder)
        return {"path": selected, "cancelled": selected is None}

    @app.get("/api/fs/recent-folders")
    async def recent_folders() -> dict[str, Any]:
        sessions = await db.list_sessions()
        seen: set[str] = set()
        folders: list[str] = []
        for s in sessions:
            td = str(s.get("target_dir") or "").strip()
            key = td.lower()
            if td and key not in seen:
                seen.add(key)
                folders.append(td)
            if len(folders) >= 8:
                break
        return {"folders": folders}

    @app.get("/api/sessions/{session_id}/compare")
    async def compare_session(session_id: str) -> dict[str, Any]:
        session = await db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        target_dir = Path(session["target_dir"])
        git_diff = await asyncio.to_thread(get_git_diff_summary, target_dir)
        current_report = await db.get_latest_artifact(session_id, "analysis_report")

        all_sessions = await db.list_sessions()
        try:
            cur_norm = str(target_dir.resolve()).lower()
        except OSError:
            cur_norm = str(target_dir).lower()
        prev_session: dict[str, Any] | None = None
        prev_report: dict[str, Any] | None = None
        for s in all_sessions:
            if s["id"] == session_id:
                continue
            try:
                other_norm = str(Path(s["target_dir"]).resolve()).lower()
            except OSError:
                continue
            if other_norm != cur_norm:
                continue
            art = await db.get_latest_artifact(s["id"], "analysis_report")
            if art:
                prev_session = {"id": s["id"], "title": s["title"], "created_at": s["created_at"]}
                prev_report = art
                break

        comparison = (
            compare_analysis_reports(current_report["payload"], prev_report["payload"])
            if current_report and prev_report
            else None
        )
        return {
            "has_previous": prev_session is not None,
            "previous_session": prev_session,
            "comparison": comparison,
            "git_diff": git_diff,
        }

    @app.get("/api/sessions/{session_id}/prescan")
    async def get_session_prescan(session_id: str) -> dict[str, Any]:
        session = await db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        extra_dirs = [Path(p) for p in (session.get("allowed_extra_dirs") or [])]
        summary = await asyncio.to_thread(
            prescan_repository, Path(session["target_dir"]), 50, extra_dirs
        )
        return {"prescan": summary}

    @app.get("/api/sessions")
    async def list_sessions() -> dict[str, Any]:
        sessions = await db.list_sessions()
        return {"sessions": sessions}

    @app.post("/api/sessions", status_code=201)
    async def create_session(req: CreateSessionRequest) -> dict[str, Any]:
        target = Path(req.target_dir).expanduser()
        if not target.is_dir():
            raise HTTPException(
                status_code=400,
                detail=f"Proje klasörü bulunamadı: {req.target_dir}",
            )
        if req.team is not None:
            team = req.team
        else:
            team = [AgentPersona.model_validate(item) for item in await db.get_default_team()]
        _validate_team_roster(team)
        resolved_extras: list[str] = []
        for raw_extra in req.allowed_extra_dirs:
            cleaned = raw_extra.strip()
            if not cleaned:
                continue
            extra_path = Path(cleaned).expanduser()
            if not extra_path.is_dir():
                raise HTTPException(
                    status_code=400,
                    detail=f"Ek izinli klasör bulunamadı: {cleaned}",
                )
            resolved_extras.append(str(extra_path.resolve()))
        lang_norm = (req.language or "tr").strip().lower()
        if lang_norm not in SUPPORTED_LANGS:
            lang_norm = "en"
        session = await db.create_session(
            title=req.title,
            target_dir=str(target.resolve()),
            task=req.task,
            max_rounds=req.max_rounds,
            team=team,
            allowed_extra_dirs=resolved_extras,
            language=lang_norm,
        )
        return {"session": session}

    @app.get("/api/sessions/{session_id}")
    async def get_session_detail(session_id: str) -> dict[str, Any]:
        session = await db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        entries = await db.list_entries(session_id)
        notes = await db.list_user_notes(session_id)
        team_codenames = _active_session_codenames(session)
        analysis_report = await db.get_latest_artifact(session_id, "analysis_report")
        implementation_plan = await db.get_latest_artifact(session_id, "implementation_plan")
        project_playbook = await db.get_latest_artifact(session_id, "project_playbook")
        is_running = session_id in running_tasks and not running_tasks[session_id].done()
        return {
            "session": session,
            "is_running": is_running,
            "is_paused": orchestrator.is_paused(session_id),
            "entries": entries,
            "user_notes": notes,
            "consensus_matrix": {
                "analysis": compute_consensus_matrix(entries, "analysis", team_codenames),
                "planning": compute_consensus_matrix(entries, "planning", team_codenames),
                "playbook": compute_consensus_matrix(entries, "playbook", team_codenames),
            },
            "telemetry": compute_session_telemetry(entries, team_codenames),
            "live_agents": orchestrator.get_live_agents(session_id),
            "analysis_report": analysis_report,
            "implementation_plan": implementation_plan,
            "project_playbook": project_playbook,
        }

    @app.delete("/api/sessions/{session_id}")
    async def delete_session(session_id: str) -> dict[str, bool]:
        existing = running_tasks.pop(session_id, None)
        if existing and not existing.done():
            existing.cancel()
        deleted = await db.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        return {"deleted": True}

    @app.put("/api/sessions/{session_id}/team")
    async def update_session_team(session_id: str, req: UpdateTeamRequest) -> dict[str, Any]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        existing = running_tasks.get(session_id)
        if existing and not existing.done():
            raise HTTPException(
                status_code=409,
                detail="Çalışan bir oturumun ekibi değiştirilemez; önce Durdur'a basın.",
            )
        _validate_team_roster(req.team)
        updated = await db.update_session_team(session_id, req.team)
        assert updated is not None
        await event_bus.publish(session_id, "session_updated", {"session": updated})
        return {"session": updated}

    @app.post("/api/sessions/{session_id}/notes", status_code=201)
    async def add_note(session_id: str, req: AddNoteRequest) -> dict[str, Any]:
        session = await db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        note = await db.add_user_note(
            session_id=session_id,
            phase=session["phase"],
            round_number=int(session["current_round"]),
            content=req.content,
        )
        await event_bus.publish(session_id, "note_added", {"note": note})
        return {"note": note}

    @app.post("/api/sessions/{session_id}/start-analysis", status_code=202)
    async def start_analysis(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        _spawn(session_id, lambda: orchestrator.run_analysis_cycle(session_id))
        return {"status": "started", "action": "analysis"}

    @app.post("/api/sessions/{session_id}/next-round", status_code=202)
    async def next_round(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        _spawn(session_id, lambda: orchestrator.run_extra_revision_round(session_id))
        return {"status": "started", "action": "next_round"}

    @app.post("/api/sessions/{session_id}/synthesize-report", status_code=202)
    async def synthesize_report(
        session_id: str,
        req: SynthesizeRequest | None = None,
    ) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        scribe = req.scribe_codename if req else None
        _spawn(
            session_id,
            lambda: orchestrator.synthesize_analysis_report(
                session_id, preferred_scribe=scribe
            ),
        )
        return {"status": "started", "action": "synthesize_report"}

    @app.post("/api/sessions/{session_id}/entries/{entry_id}/retry", status_code=202)
    async def retry_entry(session_id: str, entry_id: int) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        entries = await db.list_entries(session_id)
        target = next((e for e in entries if e["id"] == entry_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="Kayıt bulunamadı.")
        if target["success"]:
            raise HTTPException(
                status_code=400,
                detail="Yalnızca başarısız kayıtlar yeniden denenebilir.",
            )
        if target["round_type"] in _NON_RETRYABLE_ROUND_TYPES:
            raise HTTPException(
                status_code=400,
                detail="Sentez veya onay turu kayıtları tekil olarak yeniden denenemez; lütfen sentez işlemini yeniden başlatın.",
            )
        _spawn(session_id, lambda: orchestrator.retry_failed_agent(session_id, entry_id))
        return {"status": "started", "action": "retry_entry"}

    @app.post("/api/sessions/{session_id}/start-planning", status_code=202)
    async def start_planning(
        session_id: str,
        req: StartPlanningRequest | None = None,
    ) -> dict[str, str]:
        session = await db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        if not await db.get_latest_artifact(session_id, "analysis_report"):
            raise HTTPException(
                status_code=400,
                detail="Planlama fazına geçmeden önce ortak analiz raporu oluşturulmalıdır.",
            )
        existing = running_tasks.get(session_id)
        if existing and not existing.done():
            raise HTTPException(
                status_code=409,
                detail="Bu oturumda zaten devam eden bir işlem var.",
            )
        lang_code = str(session.get("language") or "tr").strip().lower()
        qa_template = _OPEN_QUESTION_NOTE_TEMPLATES.get(lang_code, _OPEN_QUESTION_NOTE_TEMPLATES["en"])
        if req is not None:
            for qa in req.open_question_answers:
                ans = qa.answer.strip()
                if ans:
                    note = await db.add_user_note(
                        session_id=session_id,
                        phase="planning",
                        round_number=0,
                        content=qa_template.format(q=qa.question.strip(), a=ans),
                    )
                    await event_bus.publish(session_id, "note_added", {"note": note})
            if req.extra_guidance and req.extra_guidance.strip():
                note = await db.add_user_note(
                    session_id=session_id,
                    phase="planning",
                    round_number=0,
                    content=req.extra_guidance.strip(),
                )
                await event_bus.publish(session_id, "note_added", {"note": note})
        _spawn(session_id, lambda: orchestrator.run_planning_cycle(session_id))
        return {"status": "started", "action": "planning"}

    @app.post("/api/sessions/{session_id}/resolve-disagreements", status_code=202)
    async def resolve_disagreements(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        _spawn(session_id, lambda: orchestrator.run_disagreement_resolution_round(session_id))
        return {"status": "started", "action": "resolve_disagreements"}

    @app.post("/api/sessions/{session_id}/synthesize-plan", status_code=202)
    async def synthesize_plan(
        session_id: str,
        req: SynthesizeRequest | None = None,
    ) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        if not await db.get_latest_artifact(session_id, "analysis_report"):
            raise HTTPException(
                status_code=400,
                detail="Plan sentezlemek için ortak analiz raporu gereklidir.",
            )
        scribe = req.scribe_codename if req else None
        _spawn(
            session_id,
            lambda: orchestrator.synthesize_implementation_plan(
                session_id, preferred_scribe=scribe
            ),
        )
        return {"status": "started", "action": "synthesize_plan"}

    @app.post("/api/sessions/{session_id}/start-playbook", status_code=202)
    async def start_playbook(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        if not await db.get_latest_artifact(session_id, "implementation_plan"):
            raise HTTPException(
                status_code=400,
                detail="Proje Kiti (Faz 3) başlatmadan önce uygulama planı oluşturulmalıdır.",
            )
        _spawn(session_id, lambda: orchestrator.run_playbook_cycle(session_id))
        return {"status": "started", "action": "playbook"}

    @app.post("/api/sessions/{session_id}/synthesize-playbook", status_code=202)
    async def synthesize_playbook(
        session_id: str,
        req: SynthesizeRequest | None = None,
    ) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        if not await db.get_latest_artifact(session_id, "implementation_plan"):
            raise HTTPException(
                status_code=400,
                detail="Proje Kiti sentezlemek için uygulama planı gereklidir.",
            )
        scribe = req.scribe_codename if req else None
        _spawn(
            session_id,
            lambda: orchestrator.synthesize_project_playbook(
                session_id, preferred_scribe=scribe
            ),
        )
        return {"status": "started", "action": "synthesize_playbook"}

    @app.post("/api/sessions/{session_id}/stop")
    async def stop_session(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        await _stop_task(session_id)
        return {"status": "stopped"}

    @app.post("/api/sessions/{session_id}/pause")
    async def pause_session(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        if session_id not in running_tasks or running_tasks[session_id].done():
            raise HTTPException(status_code=409, detail="Duraklatılacak aktif işlem yok.")
        await orchestrator.pause_session(session_id)
        return {"status": "paused"}

    @app.post("/api/sessions/{session_id}/resume")
    async def resume_session(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        if session_id not in running_tasks or running_tasks[session_id].done():
            raise HTTPException(status_code=409, detail="Devam ettirilecek aktif işlem yok.")
        await orchestrator.resume_session(session_id)
        return {"status": "running"}

    @app.post("/api/sessions/{session_id}/clear")
    async def clear_session(session_id: str) -> dict[str, Any]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        await _stop_task(session_id)
        cleared = await db.clear_session_data(session_id)
        orchestrator.clear_live_state(session_id)
        assert cleared is not None
        await event_bus.publish(session_id, "session_updated", {"session": cleared})
        return {"session": cleared}

    @app.post("/api/sessions/{session_id}/restart", status_code=202)
    async def restart_session(session_id: str) -> dict[str, str]:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        await _stop_task(session_id)
        cleared = await db.clear_session_data(session_id)
        orchestrator.clear_live_state(session_id)
        assert cleared is not None
        await event_bus.publish(session_id, "session_updated", {"session": cleared})
        _spawn(session_id, lambda: orchestrator.run_analysis_cycle(session_id))
        return {"status": "restarted", "action": "analysis"}

    @app.post("/api/sessions/{session_id}/restart-phase", status_code=202)
    async def restart_phase(session_id: str) -> dict[str, str]:
        session = await db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        target_phase = session["phase"]
        if target_phase == "planning" and not await db.get_latest_artifact(
            session_id, "analysis_report"
        ):
            raise HTTPException(
                status_code=400,
                detail="Planlama fazını yeniden başlatmak için onaylı analiz raporu gereklidir.",
            )
        if target_phase == "playbook" and not await db.get_latest_artifact(
            session_id, "implementation_plan"
        ):
            raise HTTPException(
                status_code=400,
                detail="Proje Kiti fazını yeniden başlatmak için onaylı uygulama planı gereklidir.",
            )
        await _stop_task(session_id)
        cleared = await db.clear_phase_data(session_id, target_phase)
        orchestrator.clear_live_state(session_id)
        assert cleared is not None
        await event_bus.publish(session_id, "session_updated", {"session": cleared})
        if target_phase == "analysis":
            _spawn(session_id, lambda: orchestrator.run_analysis_cycle(session_id))
        elif target_phase == "planning":
            _spawn(session_id, lambda: orchestrator.run_planning_cycle(session_id))
        else:
            _spawn(session_id, lambda: orchestrator.run_playbook_cycle(session_id))
        return {"status": "restarted_phase", "phase": target_phase}

    @app.get("/api/sessions/{session_id}/events")
    async def session_events(session_id: str) -> StreamingResponse:
        if not await db.get_session(session_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        queue = event_bus.subscribe(session_id)

        async def _stream():
            try:
                yield f"data: {json.dumps({'type': 'connected', 'session_id': session_id})}\n\n"
                while True:
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=15.0)
                        yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                event_bus.unsubscribe(session_id, queue)

        return StreamingResponse(
            _stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/api/sessions/{session_id}/export/bundle")
    async def export_bundle(
        session_id: str,
        format: Literal["md", "json"] = Query(default="md"),
    ):
        session = await db.get_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
        entries = await db.list_entries(session_id)
        notes = await db.list_user_notes(session_id)
        team_codenames = _active_session_codenames(session)
        matrices = {
            "analysis": compute_consensus_matrix(entries, "analysis", team_codenames),
            "planning": compute_consensus_matrix(entries, "planning", team_codenames),
            "playbook": compute_consensus_matrix(entries, "playbook", team_codenames),
        }
        telemetry = compute_session_telemetry(entries, team_codenames)
        analysis_report = await db.get_latest_artifact(session_id, "analysis_report")
        implementation_plan = await db.get_latest_artifact(session_id, "implementation_plan")
        project_playbook = await db.get_latest_artifact(session_id, "project_playbook")
        filename = f"{session_id}-audit-bundle.{'md' if format == 'md' else 'json'}"
        if format == "md":
            markdown = render_session_bundle_markdown(
                session=session,
                entries=entries,
                notes=notes,
                matrices=matrices,
                report_artifact=analysis_report,
                plan_artifact=implementation_plan,
                playbook_artifact=project_playbook,
                telemetry=telemetry,
                language=str(session.get("language") or "tr"),
            )
            return PlainTextResponse(
                content=markdown,
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        return JSONResponse(
            content={
                "session": session,
                "entries": entries,
                "user_notes": notes,
                "consensus_matrix": matrices,
                "telemetry": telemetry,
                "analysis_report": analysis_report,
                "implementation_plan": implementation_plan,
                "project_playbook": project_playbook,
            },
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/sessions/{session_id}/export/{kind}")
    async def export_artifact(
        session_id: str,
        kind: Literal["analysis_report", "implementation_plan", "project_playbook"],
        format: Literal["md", "json"] = Query(default="md"),
    ):
        artifact = await db.get_latest_artifact(session_id, kind)
        if not artifact:
            raise HTTPException(status_code=404, detail="İstenen çıktı henüz oluşturulmadı.")
        filename = f"{session_id}-{kind}.{'md' if format == 'md' else 'json'}"
        if format == "md":
            return PlainTextResponse(
                content=artifact["markdown"],
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        return JSONResponse(
            content=artifact["payload"],
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # Mount built Web UI static files last so /api/* always takes precedence.
    dist_path = _resolve_web_dist(web_dist_dir)
    if dist_path is not None and dist_path.is_dir():
        app.mount("/", StaticFiles(directory=str(dist_path), html=True), name="web")

    return app


app = create_app()
