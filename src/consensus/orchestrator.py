"""Async state-machine orchestrator for multi-round analysis and planning consensus."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from consensus.config import AgentPersona, BUILTIN_CLI_PROVIDERS, ProviderKind, _get_env, get_active_team
from consensus.db import BlackboardDB
from consensus.events import SessionEventBus
from consensus.prescan import prescan_repository
from consensus.prompts import (
    build_disagreement_resolution_system_prompt,
    build_disagreement_resolution_user_prompt,
    build_plan_revision_system_prompt,
    build_plan_revision_user_prompt,
    build_plan_round1_system_prompt,
    build_plan_round1_user_prompt,
    build_plan_round2_system_prompt,
    build_plan_round2_user_prompt,
    build_plan_synthesis_system_prompt,
    build_plan_synthesis_user_prompt,
    build_playbook_revision_system_prompt,
    build_playbook_revision_user_prompt,
    build_playbook_round1_system_prompt,
    build_playbook_round1_user_prompt,
    build_playbook_round2_system_prompt,
    build_playbook_round2_user_prompt,
    build_playbook_synthesis_system_prompt,
    build_playbook_synthesis_user_prompt,
    build_report_synthesis_system_prompt,
    build_report_synthesis_user_prompt,
    build_revision_system_prompt,
    build_revision_user_prompt,
    build_round1_system_prompt,
    build_round1_user_prompt,
    build_round2_system_prompt,
    build_round2_user_prompt,
    build_synthesis_signoff_system_prompt,
    build_synthesis_signoff_user_prompt,
)
from consensus.providers import ModelProvider, RunRequest, RunResult, get_provider
from consensus.providers.base import ProgressEvent, emit_progress
from consensus.renderers import (
    render_plan_markdown,
    render_playbook_markdown,
    render_report_markdown,
)
from consensus.schemas import (
    ConsensusReport,
    DisagreementResolutionOutput,
    FinalImplementationPlan,
    FinalProjectPlaybook,
    PlanRevisionOutput,
    PlanRound1Output,
    PlanRound2Output,
    PlaybookRevisionOutput,
    PlaybookRound1Output,
    PlaybookRound2Output,
    RevisionOutput,
    Round1Output,
    Round2Output,
    SynthesisSignoffOutput,
)

MAX_SYNTHESIS_SIGN_OFF_ROUNDS = 3

ProviderFactory = Callable[[ProviderKind], ModelProvider]


def compute_consensus_matrix(
    entries: list[dict[str, Any]],
    phase: str,
    team_codenames: list[str] | None = None,
) -> dict[str, Any]:
    """Build a UI-ready consensus matrix mapping finding/step IDs to each codename's stance."""
    phase_entries = [
        e
        for e in entries
        if e["phase"] == phase
        and e["success"]
        and e["payload"]
        and e.get("round_type") not in ("synthesis", "report_signoff", "plan_signoff", "playbook_signoff")
    ]
    active_roster = list(team_codenames or [])
    codenames: list[str] = list(active_roster)
    for e in phase_entries:
        if e["codename"] not in codenames:
            codenames.append(e["codename"])

    cn_lookup: dict[str, str] = {cn.lower(): cn for cn in codenames}

    def _canon(name: str | None) -> str:
        if not name:
            return ""
        return cn_lookup.get(name.strip().lower(), name.strip())

    items: dict[str, dict[str, Any]] = {}

    def _ensure_item(item_id: str, owner: str, title: str, severity_or_order: str) -> dict[str, Any]:
        canon_owner = _canon(owner)
        if item_id not in items:
            items[item_id] = {
                "id": item_id,
                "owner": canon_owner or owner,
                "title": title,
                "meta": severity_or_order,
                "stances": {cn: "PENDING" for cn in codenames},
            }
        if canon_owner in items[item_id]["stances"] and items[item_id]["stances"][canon_owner] == "PENDING":
            items[item_id]["stances"][canon_owner] = "OWNER"
        return items[item_id]

    for entry in phase_entries:
        cn = _canon(entry["codename"])
        payload = entry["payload"]
        rtype = entry["round_type"]

        if rtype == "disagreement_resolution":
            ready = bool(payload.get("ready_for_consensus"))
            for res in payload.get("resolutions", []):
                tid = res["topic_id"]
                item = _ensure_item(tid, cn, res.get("topic_title", tid), "")
                item["stances"][cn] = "REVISED" if ready else "SUGGEST_REVISION"
            continue

        if phase == "analysis":
            if rtype == "blind_review":
                for f in payload.get("findings", []):
                    _ensure_item(f["id"], cn, f["title"], f["severity"])
            elif rtype == "cross_critique":
                for c in payload.get("critiques", []):
                    target_id = c["target_finding_id"]
                    item = _ensure_item(target_id, c["target_agent"], target_id, "")
                    item["stances"][cn] = c["stance"]
                for nf in payload.get("newly_discovered_findings", []):
                    _ensure_item(nf["id"], cn, nf["title"], nf["severity"])
            elif rtype == "revision":
                for f in payload.get("updated_findings", []):
                    item = _ensure_item(f["id"], cn, f["title"], f["severity"])
                    item["title"] = f["title"]
                    item["meta"] = f["severity"]
                for r in payload.get("responses", []):
                    item = _ensure_item(r["finding_id"], cn, r["finding_id"], "")
                    item["stances"][cn] = r["resolution"]
                    if r["resolution"] in ("ACCEPTED", "REVISED"):
                        from_agent = _canon(r.get("from_agent"))
                        if from_agent in item["stances"] and item["stances"][from_agent] in (
                            "PARTIALLY_AGREE",
                            "SUGGEST_REVISION",
                        ):
                            item["stances"][from_agent] = "AGREE"
        elif phase == "planning":
            if rtype == "plan_blind":
                for s in payload.get("steps", []):
                    _ensure_item(s["id"], cn, s["title"], f"#{s['order']}")
            elif rtype == "plan_critique":
                for c in payload.get("critiques", []):
                    target_id = c["target_step_id"]
                    item = _ensure_item(target_id, c["target_agent"], target_id, "")
                    item["stances"][cn] = c["stance"]
                for ms in payload.get("missing_steps", []):
                    _ensure_item(ms["id"], cn, ms["title"], f"#{ms['order']}")
            elif rtype == "plan_revision":
                for s in payload.get("updated_steps", []):
                    item = _ensure_item(s["id"], cn, s["title"], f"#{s['order']}")
                    item["title"] = s["title"]
                    item["meta"] = f"#{s['order']}"
                for r in payload.get("responses", []):
                    item = _ensure_item(r["step_id"], cn, r["step_id"], "")
                    item["stances"][cn] = r["resolution"]
                    if r["resolution"] in ("ACCEPTED", "REVISED"):
                        from_agent = _canon(r.get("from_agent"))
                        if from_agent in item["stances"] and item["stances"][from_agent] in (
                            "PARTIALLY_AGREE",
                            "SUGGEST_REVISION",
                        ):
                            item["stances"][from_agent] = "AGREE"
        else:
            if rtype == "playbook_blind":
                for key, tag in (
                    ("task_list", "task"),
                    ("project_workflows", "wf"),
                    ("project_rules", "rule"),
                    ("recommended_skills", "skill"),
                ):
                    for obj in payload.get(key, []):
                        label = obj.get("title") or obj.get("name") or obj["id"]
                        _ensure_item(obj["id"], cn, label, tag)
            elif rtype == "playbook_critique":
                for c in payload.get("critiques", []):
                    target_id = c["target_item_id"]
                    item = _ensure_item(target_id, c["target_agent"], target_id, "")
                    item["stances"][cn] = c["stance"]
                for key, tag in (
                    ("missing_tasks", "task"),
                    ("missing_rules", "rule"),
                    ("missing_skills", "skill"),
                ):
                    for obj in payload.get(key, []):
                        label = obj.get("title") or obj.get("name") or obj["id"]
                        _ensure_item(obj["id"], cn, label, tag)
            elif rtype == "playbook_revision":
                for key, tag in (
                    ("updated_task_list", "task"),
                    ("updated_workflows", "wf"),
                    ("updated_rules", "rule"),
                    ("updated_skills", "skill"),
                ):
                    for obj in payload.get(key, []):
                        label = obj.get("title") or obj.get("name") or obj["id"]
                        item = _ensure_item(obj["id"], cn, label, tag)
                        item["title"] = label
                        item["meta"] = tag
                for r in payload.get("responses", []):
                    item = _ensure_item(r["item_id"], cn, r["item_id"], "")
                    item["stances"][cn] = r["resolution"]
                    if r["resolution"] in ("ACCEPTED", "REVISED"):
                        from_agent = _canon(r.get("from_agent"))
                        if from_agent in item["stances"] and item["stances"][from_agent] in (
                            "PARTIALLY_AGREE",
                            "SUGGEST_REVISION",
                        ):
                            item["stances"][from_agent] = "AGREE"

    rows = list(items.values())
    participating = {_canon(e["codename"]) for e in phase_entries}
    # When active team_codenames is provided, disabled historical members MUST NOT block consensus.
    if active_roster:
        eval_codenames = [cn for cn in active_roster if cn in participating] or list(active_roster)
    else:
        eval_codenames = [cn for cn in codenames if cn in participating] or codenames
    agreed_count = 0
    positive = {"OWNER", "AGREE", "ACCEPTED", "REVISED", "DEFENDED_WITH_EVIDENCE"}
    for row in rows:
        stances = [row["stances"].get(cn, "PENDING") for cn in eval_codenames]
        if stances and all(s in positive for s in stances):
            agreed_count += 1

    return {
        "phase": phase,
        "codenames": codenames,
        "active_codenames": eval_codenames,
        "rows": rows,
        "total_items": len(rows),
        "agreed_items": agreed_count,
    }


def compute_session_telemetry(
    entries: list[dict[str, Any]],
    team_codenames: list[str] | None = None,
) -> dict[str, Any]:
    """Aggregate per-codename and session-wide token, context fill, and compaction metrics."""
    per_agent: dict[str, dict[str, Any]] = {}
    for cn in team_codenames or []:
        per_agent[cn] = {
            "codename": cn,
            "total_tokens": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "thinking_tokens": 0,
            "latest_context_fill_pct": None,
            "context_window": None,
            "compaction_count": 0,
            "turns": 0,
        }

    total_tokens = 0
    total_compactions = 0
    phase_keys = ("analysis", "planning", "playbook")
    phase_round_durations: dict[str, dict[tuple[int, str, int], float]] = {pk: {} for pk in phase_keys}
    batch_counts: dict[tuple[str, int, str, str], int] = {}
    seq_synth_counter = 0
    phases: dict[str, dict[str, Any]] = {
        pk: {
            "duration_seconds": 0.0,
            "total_tokens": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "thinking_tokens": 0,
            "entry_count": 0,
        }
        for pk in phase_keys
    }

    for entry in entries:
        cn = entry["codename"]
        if cn not in per_agent:
            per_agent[cn] = {
                "codename": cn,
                "total_tokens": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cache_read_tokens": 0,
                "thinking_tokens": 0,
                "latest_context_fill_pct": None,
                "context_window": None,
                "compaction_count": 0,
                "turns": 0,
            }

        phase = str(entry.get("phase") or "analysis")
        if phase not in phases:
            phases[phase] = {
                "duration_seconds": 0.0,
                "total_tokens": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "thinking_tokens": 0,
                "entry_count": 0,
            }
            phase_round_durations[phase] = {}

        phases[phase]["entry_count"] += 1
        dur = max(0.0, float(entry.get("duration_seconds") or 0.0))
        rnum = int(entry.get("round_number") or 0)
        rtype = str(entry.get("round_type") or "")
        if rtype == "synthesis":
            seq_synth_counter += 1
            round_key = (rnum, rtype, seq_synth_counter)
        else:
            ck = (phase, rnum, rtype, cn)
            batch_idx = batch_counts.get(ck, 0)
            batch_counts[ck] = batch_idx + 1
            round_key = (rnum, rtype, batch_idx)
        prev_max = phase_round_durations[phase].get(round_key, 0.0)
        if dur > prev_max:
            phase_round_durations[phase][round_key] = dur

        usage = entry.get("usage")
        if not isinstance(usage, dict):
            continue
        rec = per_agent[cn]
        inp = int(usage.get("input_tokens") or 0)
        out = int(usage.get("output_tokens") or 0)
        cache_r = int(usage.get("cache_read_tokens") or 0)
        think = int(usage.get("thinking_tokens") or 0)
        tok = int(usage.get("total_tokens") or 0)
        rec["input_tokens"] += inp
        rec["output_tokens"] += out
        rec["cache_read_tokens"] += cache_r
        rec["thinking_tokens"] += think
        rec["total_tokens"] += tok
        total_tokens += tok
        phases[phase]["input_tokens"] += inp
        phases[phase]["output_tokens"] += out
        phases[phase]["thinking_tokens"] += think
        phases[phase]["total_tokens"] += tok
        comp = int(usage.get("compaction_count") or (1 if usage.get("compacted") else 0))
        rec["compaction_count"] += comp
        total_compactions += comp
        rec["turns"] += int(usage.get("num_turns") or 1)
        if usage.get("context_fill_pct") is not None:
            rec["latest_context_fill_pct"] = min(
                100.0, max(0.0, float(usage["context_fill_pct"]))
            )
        if usage.get("context_window") is not None:
            rec["context_window"] = int(usage["context_window"])

    total_duration_seconds = 0.0
    for pk, round_map in phase_round_durations.items():
        phase_dur = round(sum(round_map.values()), 2)
        phases[pk]["duration_seconds"] = phase_dur
        total_duration_seconds += phase_dur

    return {
        "agents": list(per_agent.values()),
        "total_tokens": total_tokens,
        "total_compactions": total_compactions,
        "total_duration_seconds": round(total_duration_seconds, 2),
        "phases": phases,
    }


def _is_retryable_empty_or_parse_error(result: RunResult) -> bool:
    """Return True only for empty, truncated, or unparseable JSON responses."""
    if result.success:
        return False
    err = (result.error or "").lower()
    if not err:
        return True
    non_retryable = (
        "timeout",
        "timed out",
        "zaman aşımı",
        "idle timeout",
        "auth",
        "unauthorized",
        "401",
        "403",
        "429",
        "limit doldu",
        "usage limit",
        "rate limit",
        "quota",
        "not found",
        "missing api key",
        "api key",
        "simulated synthesis",
        "canceled",
        "cancelled",
    )
    if any(tok in err for tok in non_retryable):
        return False
    retryable = (
        "could not extract valid",
        "empty",
        "boş",
        "json",
        "eof",
        "no output",
        "validation error",
        "unparseable",
        "unexpected end",
        "expecting value",
        "extra data",
    )
    return any(tok in err for tok in retryable)


def _strip_provider_metadata(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return ONLY neutral codename + round info + payload (never provider/model or synthesis drafts)."""
    return [
        {
            "codename": e["codename"],
            "round_number": e["round_number"],
            "round_type": e["round_type"],
            "payload": e["payload"],
        }
        for e in entries
        if e["success"] and e["payload"] is not None and e.get("round_type") != "synthesis"
    ]


def _compact_value(val: Any, max_str: int = 260) -> Any:
    if isinstance(val, str):
        return val if len(val) <= max_str else val[:max_str] + "…"
    if isinstance(val, list):
        return [_compact_value(item, max_str) for item in val]
    if isinstance(val, dict):
        return {k: _compact_value(v, max_str) for k, v in val.items()}
    return val


def _compact_blackboard_entries(
    entries: list[dict[str, Any]],
    max_chars: int = 48_000,
) -> list[dict[str, Any]]:
    """Strip provider metadata and compact older rounds if Blackboard exceeds context budget."""
    neutral = _strip_provider_metadata(entries)
    if not neutral:
        return neutral
    if len(json.dumps(neutral, ensure_ascii=False)) <= max_chars:
        return neutral

    latest_round = max(int(item["round_number"]) for item in neutral)
    compacted: list[dict[str, Any]] = []
    for item in neutral:
        if int(item["round_number"]) == latest_round:
            compacted.append(item)
        else:
            compacted.append({
                "codename": item["codename"],
                "round_number": item["round_number"],
                "round_type": item["round_type"],
                "payload": _compact_value(item["payload"], max_str=240),
            })

    if len(json.dumps(compacted, ensure_ascii=False)) <= max_chars:
        return compacted

    # Tighter second pass if still over budget.
    return [
        item
        if int(item["round_number"]) == latest_round
        else {
            "codename": item["codename"],
            "round_number": item["round_number"],
            "round_type": item["round_type"],
            "payload": _compact_value(item["payload"], max_str=110),
        }
        for item in compacted
    ]


class ConsensusOrchestrator:
    """Runs Phase 1 (Analysis), Phase 2 (Planning), and Phase 3 (Playbook) Blackboard loops."""

    def __init__(
        self,
        db: BlackboardDB,
        event_bus: SessionEventBus,
        provider_factory: ProviderFactory = get_provider,
        timeout_seconds: int | None = None,
        idle_timeout_seconds: int | None = None,
    ) -> None:
        self.db = db
        self.event_bus = event_bus
        self.provider_factory = provider_factory
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else int(_get_env("CAIRENSUS_TIMEOUT_SECONDS", "CONSENSUS_TIMEOUT_SECONDS") or "1800")
        )
        self.idle_timeout_seconds = (
            idle_timeout_seconds
            if idle_timeout_seconds is not None
            else int(_get_env("CAIRENSUS_IDLE_TIMEOUT_SECONDS", "CONSENSUS_IDLE_TIMEOUT_SECONDS") or "600")
        )
        self._live_agents: dict[str, dict[str, dict[str, Any]]] = {}
        self._pause_events: dict[str, asyncio.Event] = {}

    def get_live_agents(self, session_id: str) -> list[dict[str, Any]]:
        return list(self._live_agents.get(session_id, {}).values())

    def _reset_live_round(self, session_id: str) -> None:
        self._live_agents[session_id] = {}

    async def _refresh_quotas_and_publish(self, session_id: str) -> None:
        try:
            quota_targets = [
                p for p in ("codex", "agy") if p in BUILTIN_CLI_PROVIDERS
            ]
            results = await asyncio.gather(
                *(self.provider_factory(p).fetch_quota() for p in quota_targets),
                return_exceptions=True,
            )
            for item in results:
                if item is not None and not isinstance(item, Exception):
                    await self.db.upsert_quota(item.model_dump(mode="json"))
            quotas = await self.db.list_quotas()
            await self.event_bus.publish(session_id, "quotas_updated", {"quotas": quotas})
        except Exception:
            pass

    def _get_pause_event(self, session_id: str) -> asyncio.Event:
        ev = self._pause_events.get(session_id)
        if ev is None:
            ev = asyncio.Event()
            ev.set()
            self._pause_events[session_id] = ev
        return ev

    def is_paused(self, session_id: str) -> bool:
        ev = self._pause_events.get(session_id)
        return ev is not None and not ev.is_set()

    async def pause_session(self, session_id: str) -> dict[str, Any]:
        ev = self._get_pause_event(session_id)
        ev.clear()
        return await self._set_state(session_id, status="paused")

    async def resume_session(self, session_id: str) -> dict[str, Any]:
        ev = self._get_pause_event(session_id)
        ev.set()
        return await self._set_state(session_id, status="running")

    def reset_pause_state(self, session_id: str) -> None:
        ev = self._get_pause_event(session_id)
        ev.set()

    def clear_live_state(self, session_id: str) -> None:
        self._live_agents.pop(session_id, None)
        self.reset_pause_state(session_id)

    async def mark_stopped(self, session_id: str) -> dict[str, Any] | None:
        self.reset_pause_state(session_id)
        now = datetime.now(timezone.utc).isoformat()
        for state in self._live_agents.get(session_id, {}).values():
            if state.get("status") == "running":
                state["status"] = "failed"
                state["finished_at"] = now
                state["last_summary"] = "Kullanıcı tarafından durduruldu"
                state["last_kind"] = "status"
        updated = await self.db.update_session_state(session_id, status="stopped")
        if updated is not None:
            await self.event_bus.publish(session_id, "session_updated", {"session": updated})
        return updated

    async def _wait_if_paused(self, session_id: str) -> None:
        ev = self._get_pause_event(session_id)
        if not ev.is_set():
            await self._set_state(session_id, status="paused")
            await ev.wait()
            await self._set_state(session_id, status="running")

    def _team_from_session(self, session: dict[str, Any]) -> list[AgentPersona]:
        roster = [AgentPersona.model_validate(item) for item in session["team"]]
        active = get_active_team(roster)
        if not active:
            raise ValueError("En az bir aktif ekip üyesi gereklidir.")
        return active

    async def _set_state(
        self,
        session_id: str,
        *,
        phase: str | None = None,
        status: str | None = None,
        current_round: int | None = None,
    ) -> dict[str, Any]:
        updated = await self.db.update_session_state(
            session_id,
            phase=phase,
            status=status,
            current_round=current_round,
        )
        assert updated is not None
        await self.event_bus.publish(session_id, "session_updated", {"session": updated})
        return updated

    async def _run_provider_with_retry(
        self,
        provider: ModelProvider,
        request: RunRequest,
    ) -> RunResult:
        """Execute a provider run with 1x automatic retry on empty/unparseable JSON responses."""
        first = await provider.run(request)
        if not _is_retryable_empty_or_parse_error(first):
            return first

        await emit_progress(
            request.on_progress,
            ProgressEvent(
                codename=request.persona.codename,
                kind="status",
                summary="Boş/eksik yanıt alındı, otomatik yeniden deneniyor (2/2)...",
            ),
        )
        second = await provider.run(request)
        second.duration_seconds = float(first.duration_seconds or 0.0) + float(
            second.duration_seconds or 0.0
        )
        return second

    async def _run_agent(
        self,
        *,
        session_id: str,
        persona: AgentPersona,
        target_dir: Path,
        phase: str,
        round_number: int,
        round_type: str,
        system_prompt: str,
        user_prompt: str,
        output_schema: type,
    ) -> dict[str, Any]:
        started_at = datetime.now(timezone.utc).isoformat()
        live_state: dict[str, Any] = {
            "codename": persona.codename,
            "phase": phase,
            "round_number": round_number,
            "round_type": round_type,
            "status": "running",
            "started_at": started_at,
            "finished_at": None,
            "duration_seconds": None,
            "step_count": 0,
            "last_summary": "Başlatılıyor...",
            "last_kind": "status",
            "recent_events": [
                {
                    "timestamp": started_at,
                    "kind": "status",
                    "summary": "Başlatılıyor...",
                    "detail": None,
                }
            ],
        }
        self._live_agents.setdefault(session_id, {})[persona.codename] = live_state

        await self.event_bus.publish(
            session_id,
            "agent_started",
            {
                "codename": persona.codename,
                "phase": phase,
                "round_number": round_number,
                "round_type": round_type,
                "live_state": dict(live_state),
            },
        )

        async def _on_progress(event: ProgressEvent) -> None:
            ts = datetime.now(timezone.utc).isoformat()
            live_state["last_summary"] = event.summary
            live_state["last_kind"] = event.kind
            if event.kind in {"tool_call", "thinking"}:
                live_state["step_count"] = int(live_state["step_count"]) + 1
            live_state["recent_events"] = (
                list(live_state["recent_events"])
                + [
                    {
                        "timestamp": ts,
                        "kind": event.kind,
                        "summary": event.summary,
                        "detail": event.detail,
                    }
                ]
            )[-12:]
            await self.event_bus.publish(
                session_id,
                "agent_progress",
                {
                    "codename": persona.codename,
                    "phase": phase,
                    "round_number": round_number,
                    "round_type": round_type,
                    "kind": event.kind,
                    "summary": event.summary,
                    "detail": event.detail,
                    "step_count": live_state["step_count"],
                    "timestamp": ts,
                },
            )

        session = await self.db.get_session(session_id)
        extra_dirs = [Path(p) for p in (session.get("allowed_extra_dirs") or [])] if session else []
        provider = self.provider_factory(persona.provider)
        request = RunRequest(
            persona=persona,
            target_dir=target_dir,
            allowed_extra_dirs=extra_dirs,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            output_schema=output_schema,
            timeout_seconds=self.timeout_seconds,
            idle_timeout_seconds=self.idle_timeout_seconds,
            on_progress=_on_progress,
        )
        result: RunResult = await self._run_provider_with_retry(provider, request)
        if result.quota is not None:
            await self.db.upsert_quota(result.quota.model_dump(mode="json"))
        finished_at = datetime.now(timezone.utc).isoformat()
        live_state["status"] = "completed" if result.success else "failed"
        live_state["finished_at"] = finished_at
        live_state["duration_seconds"] = result.duration_seconds
        live_state["last_summary"] = (
            f"Tamamlandı ({result.duration_seconds:.1f}s)"
            if result.success
            else f"Hata: {(result.error or 'Bilinmeyen hata')[:100]}"
        )
        live_state["last_kind"] = "status"
        entry = await self.db.add_entry(
            session_id=session_id,
            phase=phase,
            round_number=round_number,
            round_type=round_type,
            codename=persona.codename,
            provider=persona.provider,
            model=persona.model,
            success=result.success,
            payload=result.parsed_output,
            error=result.error,
            duration_seconds=result.duration_seconds,
            usage=result.usage.model_dump(mode="json") if result.usage else None,
        )
        event_name = "agent_completed" if result.success else "agent_failed"
        await self.event_bus.publish(
            session_id,
            event_name,
            {
                "codename": persona.codename,
                "phase": phase,
                "round_number": round_number,
                "round_type": round_type,
                "duration_seconds": result.duration_seconds,
                "error": result.error,
                "entry": entry,
                "live_state": dict(live_state),
            },
        )
        return entry

    def _latest_findings_by_agent(self, entries: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        findings_map: dict[str, list[dict[str, Any]]] = {}
        for e in entries:
            if e["phase"] != "analysis" or not e["success"] or not e["payload"]:
                continue
            cn = e["codename"]
            payload = e["payload"]
            if e["round_type"] == "blind_review":
                findings_map[cn] = list(payload.get("findings", []))
            elif e["round_type"] == "cross_critique":
                new_f = payload.get("newly_discovered_findings", [])
                if new_f:
                    findings_map.setdefault(cn, []).extend(new_f)
            elif e["round_type"] == "revision":
                findings_map[cn] = list(payload.get("updated_findings", []))
        return findings_map

    def _latest_steps_by_agent(self, entries: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        steps_map: dict[str, list[dict[str, Any]]] = {}
        for e in entries:
            if e["phase"] != "planning" or not e["success"] or not e["payload"]:
                continue
            cn = e["codename"]
            payload = e["payload"]
            if e["round_type"] == "plan_blind":
                steps_map[cn] = list(payload.get("steps", []))
            elif e["round_type"] == "plan_critique":
                missing = payload.get("missing_steps", [])
                if missing:
                    steps_map.setdefault(cn, []).extend(missing)
            elif e["round_type"] == "plan_revision":
                steps_map[cn] = list(payload.get("updated_steps", []))
        return steps_map

    def _latest_playbook_by_agent(self, entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        pb_map: dict[str, dict[str, Any]] = {}
        for e in entries:
            if e["phase"] != "playbook" or not e["success"] or not e["payload"]:
                continue
            cn = e["codename"]
            payload = e["payload"]
            if e["round_type"] == "playbook_blind":
                pb_map[cn] = {
                    "task_list": list(payload.get("task_list", [])),
                    "checklists": list(payload.get("checklists", [])),
                    "tech_stack": list(payload.get("tech_stack", [])),
                    "project_workflows": list(payload.get("project_workflows", [])),
                    "project_rules": list(payload.get("project_rules", [])),
                    "recommended_skills": list(payload.get("recommended_skills", [])),
                }
            elif e["round_type"] == "playbook_critique":
                slot = pb_map.setdefault(cn, {
                    "task_list": [], "checklists": [], "tech_stack": [],
                    "project_workflows": [], "project_rules": [], "recommended_skills": [],
                })
                if payload.get("missing_tasks"):
                    slot["task_list"].extend(payload["missing_tasks"])
                if payload.get("missing_rules"):
                    slot["project_rules"].extend(payload["missing_rules"])
                if payload.get("missing_skills"):
                    slot["recommended_skills"].extend(payload["missing_skills"])
            elif e["round_type"] == "playbook_revision":
                pb_map[cn] = {
                    "task_list": list(payload.get("updated_task_list", [])),
                    "checklists": list(payload.get("updated_checklists", [])),
                    "tech_stack": list(payload.get("updated_tech_stack", [])),
                    "project_workflows": list(payload.get("updated_workflows", [])),
                    "project_rules": list(payload.get("updated_rules", [])),
                    "recommended_skills": list(payload.get("updated_skills", [])),
                }
        return pb_map

    def _critiques_for_agent(
        self,
        entries: list[dict[str, Any]],
        phase: str,
        codename: str,
    ) -> list[dict[str, Any]]:
        if phase == "analysis":
            critique_type = "cross_critique"
        elif phase == "planning":
            critique_type = "plan_critique"
        else:
            critique_type = "playbook_critique"
        collected: list[dict[str, Any]] = []
        for e in entries:
            if e["phase"] != phase or e["round_type"] != critique_type or not e["success"] or not e["payload"]:
                continue
            if e["codename"] == codename:
                continue
            for c in e["payload"].get("critiques", []):
                if c.get("target_agent", "").lower() == codename.lower():
                    collected.append({"from_agent": e["codename"], **c})
        return collected

    def _peer_latest_updates(
        self,
        entries: list[dict[str, Any]],
        phase: str,
        own_codename: str,
    ) -> list[dict[str, Any]]:
        """Gather each peer's latest revisions, defenses, new discoveries, and hybrid proposals."""
        if phase == "analysis":
            critique_type = "cross_critique"
            revision_type = "revision"
            new_item_keys: tuple[str, ...] = ("newly_discovered_findings",)
            updated_keys: tuple[str, ...] = ("updated_findings",)
        elif phase == "planning":
            critique_type = "plan_critique"
            revision_type = "plan_revision"
            new_item_keys = ("missing_steps",)
            updated_keys = ("updated_steps",)
        else:
            critique_type = "playbook_critique"
            revision_type = "playbook_revision"
            new_item_keys = ("missing_tasks", "missing_rules", "missing_skills")
            updated_keys = (
                "updated_task_list",
                "updated_checklists",
                "updated_tech_stack",
                "updated_workflows",
                "updated_rules",
                "updated_skills",
            )

        by_peer: dict[str, dict[str, Any]] = {}

        def _ensure_peer(codename: str) -> dict[str, Any]:
            if codename not in by_peer:
                by_peer[codename] = {"codename": codename}
            return by_peer[codename]

        for e in entries:
            if e["phase"] != phase or not e["success"] or not e["payload"]:
                continue
            cn = e["codename"]
            if cn == own_codename:
                continue
            payload = e["payload"]
            rtype = e["round_type"]

            if rtype == critique_type:
                for nk in new_item_keys:
                    new_items = payload.get(nk)
                    if new_items:
                        slot = _ensure_peer(cn)
                        slot[nk] = list(new_items)
            elif rtype == revision_type:
                slot = _ensure_peer(cn)
                rev_obj: dict[str, Any] = {
                    "round_number": e["round_number"],
                    "responses": payload.get("responses", []),
                    "ready_for_consensus": bool(payload.get("ready_for_consensus")),
                    "unresolved_items": payload.get("unresolved_items", []),
                }
                for uk in updated_keys:
                    rev_obj[uk] = payload.get(uk, [])
                slot["latest_revision"] = rev_obj
            elif rtype == "disagreement_resolution":
                slot = _ensure_peer(cn)
                slot["latest_disagreement_resolution"] = {
                    "round_number": e["round_number"],
                    "resolutions": payload.get("resolutions", []),
                    "ready_for_consensus": bool(payload.get("ready_for_consensus")),
                    "remaining_blockers": payload.get("remaining_blockers", []),
                }

        return list(by_peer.values())

    def _check_unanimous_consensus(self, round_entries: list[dict[str, Any]]) -> bool:
        if not round_entries:
            return False
        successful = [e for e in round_entries if e["success"] and e["payload"]]
        if len(successful) != len(round_entries):
            return False
        return all(
            bool(e["payload"].get("ready_for_consensus"))
            and not e["payload"].get("unresolved_items")
            for e in successful
        )

    def _has_hard_disagreements(
        self,
        entries: list[dict[str, Any]],
        phase: str,
        team_codenames: list[str],
    ) -> bool:
        matrix = compute_consensus_matrix(entries, phase, team_codenames)
        eval_cns = matrix.get("active_codenames") or team_codenames
        return any(
            any(row["stances"].get(cn) == "DISAGREE" for cn in eval_cns)
            for row in matrix["rows"]
        )

    async def _run_revision_round(
        self,
        session: dict[str, Any],
        phase: str,
        round_number: int,
    ) -> list[dict[str, Any]]:
        session_id = session["id"]
        target_dir = Path(session["target_dir"])
        team = self._team_from_session(session)
        entries = await self.db.list_entries(session_id, phase=phase)
        if phase in ("planning", "playbook"):
            notes = [n["content"] for n in await self.db.list_user_notes(session_id)]
        else:
            notes = [n["content"] for n in await self.db.list_user_notes(session_id, phase=phase)]

        await self._set_state(session_id, phase=phase, status="running", current_round=round_number)
        self._reset_live_round(session_id)

        if phase == "analysis":
            own_map = self._latest_findings_by_agent(entries)
            coros = [
                self._run_agent(
                    session_id=session_id,
                    persona=persona,
                    target_dir=target_dir,
                    phase="analysis",
                    round_number=round_number,
                    round_type="revision",
                    system_prompt=build_revision_system_prompt(persona.codename, str(session.get("language") or "tr")),
                    user_prompt=build_revision_user_prompt(
                        str(target_dir),
                        session["task"],
                        own_findings=own_map.get(persona.codename, []),
                        critiques_received=self._critiques_for_agent(entries, "analysis", persona.codename),
                        user_notes=notes,
                        round_number=round_number,
                        peer_latest_updates=self._peer_latest_updates(entries, "analysis", persona.codename),
                    ),
                    output_schema=RevisionOutput,
                )
                for persona in team
            ]
        elif phase == "planning":
            own_map = self._latest_steps_by_agent(entries)
            coros = [
                self._run_agent(
                    session_id=session_id,
                    persona=persona,
                    target_dir=target_dir,
                    phase="planning",
                    round_number=round_number,
                    round_type="plan_revision",
                    system_prompt=build_plan_revision_system_prompt(persona.codename, str(session.get("language") or "tr")),
                    user_prompt=build_plan_revision_user_prompt(
                        str(target_dir),
                        session["task"],
                        own_steps=own_map.get(persona.codename, []),
                        critiques_received=self._critiques_for_agent(entries, "planning", persona.codename),
                        user_notes=notes,
                        round_number=round_number,
                        peer_latest_updates=self._peer_latest_updates(entries, "planning", persona.codename),
                    ),
                    output_schema=PlanRevisionOutput,
                )
                for persona in team
            ]
        else:
            own_pb = self._latest_playbook_by_agent(entries)
            coros = [
                self._run_agent(
                    session_id=session_id,
                    persona=persona,
                    target_dir=target_dir,
                    phase="playbook",
                    round_number=round_number,
                    round_type="playbook_revision",
                    system_prompt=build_playbook_revision_system_prompt(persona.codename, str(session.get("language") or "tr")),
                    user_prompt=build_playbook_revision_user_prompt(
                        str(target_dir),
                        session["task"],
                        own_playbook=own_pb.get(persona.codename, {}),
                        critiques_received=self._critiques_for_agent(entries, "playbook", persona.codename),
                        user_notes=notes,
                        round_number=round_number,
                        peer_latest_updates=self._peer_latest_updates(entries, "playbook", persona.codename),
                    ),
                    output_schema=PlaybookRevisionOutput,
                )
                for persona in team
            ]

        results = await asyncio.gather(*coros)
        await self.event_bus.publish(
            session_id,
            "round_completed",
            {
                "phase": phase,
                "round_number": round_number,
                "consensus": self._check_unanimous_consensus(results),
            },
        )
        await self._refresh_quotas_and_publish(session_id)
        return results

    async def run_analysis_cycle(self, session_id: str) -> None:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        team = self._team_from_session(session)
        target_dir = Path(session["target_dir"])
        max_rounds = int(session["max_rounds"])

        try:
            # Fast read-only static pre-scan before Round 1 (strictly non-markdown, includes approved extra dirs)
            extra_dirs = [Path(p) for p in (session.get("allowed_extra_dirs") or [])]
            prescan_summary = await asyncio.to_thread(
                prescan_repository, target_dir, 50, extra_dirs
            )

            # Round 1: Blind Parallel Review
            await self._set_state(session_id, phase="analysis", status="running", current_round=1)
            self._reset_live_round(session_id)
            r1_results = await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=persona,
                        target_dir=target_dir,
                        phase="analysis",
                        round_number=1,
                        round_type="blind_review",
                        system_prompt=build_round1_system_prompt(persona.codename, str(session.get("language") or "tr")),
                        user_prompt=build_round1_user_prompt(
                            str(target_dir),
                            session["task"],
                            persona_codename=persona.codename,
                            prescan_summary=prescan_summary,
                        ),
                        output_schema=Round1Output,
                    )
                    for persona in team
                )
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": "analysis", "round_number": 1},
            )
            await self._refresh_quotas_and_publish(session_id)

            r1_ok = [e for e in r1_results if e["success"] and e["payload"]]
            if not r1_ok:
                await self._set_state(session_id, phase="analysis", status="failed")
                await self.event_bus.publish(
                    session_id,
                    "error",
                    {"message": "All team members failed in Analysis Round 1; retry failed entries or adjust team."},
                )
                return

            if len(team) == 1:
                await self._wait_if_paused(session_id)
                await self.synthesize_analysis_report(session_id)
                return

            # Round 2: Cross-Critique Parallel
            await self._wait_if_paused(session_id)
            await self._set_state(session_id, phase="analysis", status="running", current_round=2)
            self._reset_live_round(session_id)
            notes = [n["content"] for n in await self.db.list_user_notes(session_id, phase="analysis")]
            r1_neutral = _strip_provider_metadata(r1_results)
            await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=persona,
                        target_dir=target_dir,
                        phase="analysis",
                        round_number=2,
                        round_type="cross_critique",
                        system_prompt=build_round2_system_prompt(persona.codename, str(session.get("language") or "tr")),
                        user_prompt=build_round2_user_prompt(
                            str(target_dir),
                            session["task"],
                            peer_round1_entries=[
                                item for item in r1_neutral if item["codename"] != persona.codename
                            ],
                            user_notes=notes,
                        ),
                        output_schema=Round2Output,
                    )
                    for persona in team
                )
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": "analysis", "round_number": 2},
            )
            await self._refresh_quotas_and_publish(session_id)

            # Round 3..max_rounds: Defense & Revision
            reached = False
            start_round = 3
            if max_rounds < start_round:
                max_rounds = start_round
            for rnd in range(start_round, max_rounds + 1):
                await self._wait_if_paused(session_id)
                rev_results = await self._run_revision_round(session, "analysis", rnd)
                all_analysis = await self.db.list_entries(session_id, phase="analysis")
                if self._check_unanimous_consensus(rev_results) and not self._has_hard_disagreements(
                    all_analysis, "analysis", [p.codename for p in team]
                ):
                    reached = True
                    break

            if reached:
                await self._wait_if_paused(session_id)
                await self.synthesize_analysis_report(session_id)
            else:
                await self._set_state(session_id, phase="analysis", status="deadlock_review")
        except asyncio.CancelledError:
            await self.mark_stopped(session_id)
            raise
        except Exception as exc:
            await self._set_state(session_id, status="failed")
            await self.event_bus.publish(session_id, "error", {"message": str(exc)})
            raise

    async def run_extra_revision_round(self, session_id: str) -> None:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        phase = session["phase"]
        team = self._team_from_session(session)
        target_dir = Path(session["target_dir"])
        phase_entries = await self.db.list_entries(session_id, phase=phase)

        round_type_map = {
            "analysis": ("blind_review", "cross_critique"),
            "planning": ("plan_blind", "plan_critique"),
            "playbook": ("playbook_blind", "playbook_critique"),
        }
        blind_type, critique_type = round_type_map.get(phase, ("blind_review", "cross_critique"))
        r1_success = [e for e in phase_entries if e["round_type"] == blind_type and e["success"] and e["payload"]]
        r2_success = [e for e in phase_entries if e["round_type"] == critique_type and e["success"] and e["payload"]]
        needs_round2 = len(team) > 1 and bool(r1_success) and not r2_success

        try:
            if needs_round2:
                await self._set_state(session_id, phase=phase, status="running", current_round=2)
                self._reset_live_round(session_id)
                r1_neutral = _strip_provider_metadata(r1_success)
                if phase == "analysis":
                    notes = [n["content"] for n in await self.db.list_user_notes(session_id, phase="analysis")]
                    coros = [
                        self._run_agent(
                            session_id=session_id,
                            persona=persona,
                            target_dir=target_dir,
                            phase="analysis",
                            round_number=2,
                            round_type="cross_critique",
                            system_prompt=build_round2_system_prompt(persona.codename, str(session.get("language") or "tr")),
                            user_prompt=build_round2_user_prompt(
                                str(target_dir),
                                session["task"],
                                peer_round1_entries=[i for i in r1_neutral if i["codename"] != persona.codename],
                                user_notes=notes,
                            ),
                            output_schema=Round2Output,
                        )
                        for persona in team
                    ]
                elif phase == "planning":
                    report_art = await self.db.get_latest_artifact(session_id, "analysis_report")
                    if not report_art:
                        raise ValueError("Missing analysis report artifact.")
                    notes = [n["content"] for n in await self.db.list_user_notes(session_id)]
                    coros = [
                        self._run_agent(
                            session_id=session_id,
                            persona=persona,
                            target_dir=target_dir,
                            phase="planning",
                            round_number=2,
                            round_type="plan_critique",
                            system_prompt=build_plan_round2_system_prompt(persona.codename, str(session.get("language") or "tr")),
                            user_prompt=build_plan_round2_user_prompt(
                                str(target_dir),
                                session["task"],
                                approved_report=report_art["payload"],
                                peer_plan_entries=[i for i in r1_neutral if i["codename"] != persona.codename],
                                user_notes=notes,
                            ),
                            output_schema=PlanRound2Output,
                        )
                        for persona in team
                    ]
                else:
                    report_art = await self.db.get_latest_artifact(session_id, "analysis_report")
                    plan_art = await self.db.get_latest_artifact(session_id, "implementation_plan")
                    if not report_art or not plan_art:
                        raise ValueError("Missing analysis report or implementation plan artifact.")
                    notes = [n["content"] for n in await self.db.list_user_notes(session_id)]
                    coros = [
                        self._run_agent(
                            session_id=session_id,
                            persona=persona,
                            target_dir=target_dir,
                            phase="playbook",
                            round_number=2,
                            round_type="playbook_critique",
                            system_prompt=build_playbook_round2_system_prompt(persona.codename, str(session.get("language") or "tr")),
                            user_prompt=build_playbook_round2_user_prompt(
                                str(target_dir),
                                session["task"],
                                approved_report=report_art["payload"],
                                approved_plan=plan_art["payload"],
                                peer_playbook_entries=[i for i in r1_neutral if i["codename"] != persona.codename],
                                user_notes=notes,
                            ),
                            output_schema=PlaybookRound2Output,
                        )
                        for persona in team
                    ]
                await asyncio.gather(*coros)
                await self.event_bus.publish(
                    session_id,
                    "round_completed",
                    {"phase": phase, "round_number": 2},
                )
                await self._refresh_quotas_and_publish(session_id)
                await self._wait_if_paused(session_id)
                next_round = 3
            else:
                next_round = int(session["current_round"]) + 1

            rev_results = await self._run_revision_round(session, phase, next_round)
            all_phase_entries = await self.db.list_entries(session_id, phase=phase)
            if self._check_unanimous_consensus(rev_results) and not self._has_hard_disagreements(
                all_phase_entries, phase, [p.codename for p in team]
            ):
                if phase == "analysis":
                    await self.synthesize_analysis_report(session_id)
                elif phase == "planning":
                    await self.synthesize_implementation_plan(session_id)
                else:
                    await self.synthesize_project_playbook(session_id)
            else:
                await self._set_state(session_id, phase=phase, status="deadlock_review")
        except asyncio.CancelledError:
            await self.mark_stopped(session_id)
            raise
        except Exception as exc:
            await self._set_state(session_id, status="failed")
            await self.event_bus.publish(session_id, "error", {"message": str(exc)})
            raise

    @staticmethod
    def _ordered_scribes(
        team: list[AgentPersona],
        preferred_scribe: str | None = None,
    ) -> list[AgentPersona]:
        if not preferred_scribe:
            return list(team)
        needle = preferred_scribe.strip().lower()
        preferred = [p for p in team if p.codename.lower() == needle]
        rest = [p for p in team if p.codename.lower() != needle]
        return [*preferred, *rest]

    async def _run_synthesis_with_fallback(
        self,
        *,
        session_id: str,
        team: list[AgentPersona],
        target_dir: Path,
        phase: str,
        round_number: int,
        start_summary: str,
        ready_prefix: str,
        system_prompt_builder: Callable[[str], str],
        user_prompt: str,
        output_schema: type[Any],
        default_error: str,
        preferred_scribe: str | None = None,
        attempt: int = 1,
        max_attempts: int = MAX_SYNTHESIS_SIGN_OFF_ROUNDS,
    ) -> tuple[AgentPersona, RunResult]:
        errors: list[str] = []
        ordered = self._ordered_scribes(team, preferred_scribe)
        for idx, scribe in enumerate(ordered):
            started_at = datetime.now(timezone.utc).isoformat()
            msg = (
                start_summary
                if idx == 0
                else f"Yedek yazman ({scribe.codename}) ile yeniden deneniyor..."
            )
            live_state: dict[str, Any] = {
                "codename": scribe.codename,
                "phase": phase,
                "round_number": round_number,
                "round_type": "synthesis",
                "attempt": attempt,
                "max_attempts": max_attempts,
                "status": "running",
                "started_at": started_at,
                "finished_at": None,
                "duration_seconds": None,
                "step_count": 0,
                "last_summary": msg,
                "last_kind": "status",
                "recent_events": [
                    {"timestamp": started_at, "kind": "status", "summary": msg, "detail": None}
                ],
            }
            self._live_agents.setdefault(session_id, {})[scribe.codename] = live_state
            await self.event_bus.publish(
                session_id,
                "agent_started",
                {
                    "codename": scribe.codename,
                    "phase": phase,
                    "round_number": round_number,
                    "round_type": "synthesis",
                    "live_state": dict(live_state),
                },
            )

            async def _on_synth_progress(
                event: ProgressEvent,
                _scribe: AgentPersona = scribe,
                _live: dict[str, Any] = live_state,
            ) -> None:
                ts = datetime.now(timezone.utc).isoformat()
                _live["last_summary"] = event.summary
                _live["last_kind"] = event.kind
                if event.kind in {"tool_call", "thinking"}:
                    _live["step_count"] = int(_live["step_count"]) + 1
                _live["recent_events"] = (
                    list(_live["recent_events"])
                    + [{"timestamp": ts, "kind": event.kind, "summary": event.summary, "detail": event.detail}]
                )[-12:]
                await self.event_bus.publish(
                    session_id,
                    "agent_progress",
                    {
                        "codename": _scribe.codename,
                        "phase": phase,
                        "round_number": round_number,
                        "round_type": "synthesis",
                        "kind": event.kind,
                        "summary": event.summary,
                        "detail": event.detail,
                        "step_count": _live["step_count"],
                        "timestamp": ts,
                    },
                )

            session = await self.db.get_session(session_id)
            extra_dirs = [Path(p) for p in (session.get("allowed_extra_dirs") or [])] if session else []
            provider = self.provider_factory(scribe.provider)
            result = await self._run_provider_with_retry(
                provider,
                RunRequest(
                    persona=scribe,
                    target_dir=target_dir,
                    allowed_extra_dirs=extra_dirs,
                    system_prompt=system_prompt_builder(scribe.codename),
                    user_prompt=user_prompt,
                    output_schema=output_schema,
                    timeout_seconds=self.timeout_seconds,
                    idle_timeout_seconds=self.idle_timeout_seconds,
                    on_progress=_on_synth_progress,
                ),
            )
            if result.quota is not None:
                await self.db.upsert_quota(result.quota.model_dump(mode="json"))
            live_state["status"] = "completed" if result.success else "failed"
            live_state["finished_at"] = datetime.now(timezone.utc).isoformat()
            live_state["duration_seconds"] = result.duration_seconds
            live_state["last_summary"] = (
                f"{ready_prefix} ({result.duration_seconds:.1f}s)"
                if result.success
                else f"Hata: {(result.error or 'Sentez hatası')[:100]}"
            )
            synth_entry = await self.db.add_entry(
                session_id=session_id,
                phase=phase,
                round_number=round_number,
                round_type="synthesis",
                codename=scribe.codename,
                provider=scribe.provider,
                model=scribe.model,
                success=result.success,
                payload=result.parsed_output,
                error=result.error,
                duration_seconds=result.duration_seconds,
                usage=result.usage.model_dump(mode="json") if result.usage else None,
            )
            await self.event_bus.publish(
                session_id,
                "agent_completed" if result.success else "agent_failed",
                {
                    "codename": scribe.codename,
                    "phase": phase,
                    "round_number": round_number,
                    "round_type": "synthesis",
                    "duration_seconds": result.duration_seconds,
                    "error": result.error,
                    "entry": synth_entry,
                    "live_state": dict(live_state),
                },
            )
            await self._refresh_quotas_and_publish(session_id)
            if result.success and result.parsed_output is not None:
                return scribe, result
            errors.append(f"{scribe.codename}: {result.error or default_error}")

        await self._set_state(session_id, status="deadlock_review")
        err = "; ".join(errors) if errors else default_error
        await self.event_bus.publish(session_id, "error", {"message": err})
        raise RuntimeError(err)

    async def _run_peer_signoff_loop(
        self,
        *,
        session: dict[str, Any],
        team: list[AgentPersona],
        phase: str,
        kind: str,
        round_number: int,
        start_summary: str,
        ready_prefix: str,
        system_prompt_builder: Callable[[str], str],
        user_prompt_builder: Callable[[list[dict[str, Any]] | None], str],
        output_schema: type[Any],
        render_markdown: Callable[[Any], str],
        user_notes: list[str],
        default_error: str,
        preferred_scribe: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        session_id = session["id"]
        target_dir = Path(session["target_dir"])
        if kind == "analysis_report":
            signoff_round_type = "report_signoff"
        elif kind == "implementation_plan":
            signoff_round_type = "plan_signoff"
        else:
            signoff_round_type = "playbook_signoff"
        revision_requests: list[dict[str, Any]] | None = None

        await self._set_state(session_id, phase=phase, status="synthesizing")
        lang = str(session.get("language") or "tr")

        for attempt in range(1, MAX_SYNTHESIS_SIGN_OFF_ROUNDS + 1):
            await self._wait_if_paused(session_id)
            self._reset_live_round(session_id)
            attempt_summary = (
                f"{start_summary} (Deneme {attempt}/{MAX_SYNTHESIS_SIGN_OFF_ROUNDS})"
                if attempt == 1
                else f"Revize istekleri uygulanarak yeniden sentezleniyor (Deneme {attempt}/{MAX_SYNTHESIS_SIGN_OFF_ROUNDS})..."
            )
            active_scribe, result = await self._run_synthesis_with_fallback(
                session_id=session_id,
                team=team,
                target_dir=target_dir,
                phase=phase,
                round_number=round_number,
                start_summary=attempt_summary,
                ready_prefix=ready_prefix,
                system_prompt_builder=system_prompt_builder,
                user_prompt=user_prompt_builder(revision_requests),
                output_schema=output_schema,
                default_error=default_error,
                preferred_scribe=preferred_scribe,
                attempt=attempt,
                max_attempts=MAX_SYNTHESIS_SIGN_OFF_ROUNDS,
            )

            validated = output_schema.model_validate(result.parsed_output)
            draft_payload = validated.model_dump(mode="json")
            draft_markdown = render_markdown(validated, lang)

            # Solo active member: no peer available for sign-off.
            peers = [p for p in team if p.codename != active_scribe.codename]
            if not peers:
                return draft_payload, draft_markdown

            # Mandatory unanimous peer sign-off round.
            await self._wait_if_paused(session_id)
            self._reset_live_round(session_id)
            peer_entries = await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=peer,
                        target_dir=target_dir,
                        phase=phase,
                        round_number=round_number,
                        round_type=signoff_round_type,
                        system_prompt=build_synthesis_signoff_system_prompt(peer.codename, kind, lang),
                        user_prompt=build_synthesis_signoff_user_prompt(
                            str(target_dir),
                            session["task"],
                            kind=kind,
                            draft_payload=draft_payload,
                            draft_markdown=draft_markdown,
                            user_notes=user_notes,
                            attempt=attempt,
                        ),
                        output_schema=SynthesisSignoffOutput,
                    )
                    for peer in peers
                )
            )
            await self._refresh_quotas_and_publish(session_id)

            successful_peers = [e for e in peer_entries if e["success"] and e["payload"]]
            all_approved = (
                len(successful_peers) == len(peers)
                and all(
                    bool(e["payload"].get("approved"))
                    and not (e["payload"].get("revision_requests") or [])
                    for e in successful_peers
                )
            )
            if all_approved:
                return draft_payload, draft_markdown

            # Collect every peer's revision requests (or failure notice) for the next attempt.
            next_requests: list[dict[str, Any]] = []
            for entry in peer_entries:
                if not entry["success"] or not entry["payload"]:
                    next_requests.append({
                        "from_agent": entry["codename"],
                        "revision_requests": [f"Sign-off round failed: {entry.get('error') or 'unknown error'}"],
                    })
                else:
                    reqs = list(entry["payload"].get("revision_requests") or [])
                    if not entry["payload"].get("approved") or reqs:
                        next_requests.append({
                            "from_agent": entry["codename"],
                            "summary": entry["payload"].get("summary", ""),
                            "revision_requests": reqs or [entry["payload"].get("summary") or "Draft was not approved."],
                        })
            revision_requests = next_requests

        await self._set_state(session_id, phase=phase, status="deadlock_review")
        summary_msg = (
            f"Sentez {MAX_SYNTHESIS_SIGN_OFF_ROUNDS} onay turu sonunda tüm modellerin "
            "oybirliğini alamadı; lütfen revize isteklerini inceleyin."
        )
        await self.event_bus.publish(session_id, "error", {"message": summary_msg})
        raise RuntimeError(summary_msg)

    async def synthesize_analysis_report(
        self,
        session_id: str,
        preferred_scribe: str | None = None,
    ) -> dict[str, Any]:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        team = self._team_from_session(session)
        target_dir = Path(session["target_dir"])
        entries = await self.db.list_entries(session_id, phase="analysis")
        notes = [n["content"] for n in await self.db.list_user_notes(session_id, phase="analysis")]
        summary_data = {
            "entries": _compact_blackboard_entries(entries),
            "consensus_matrix": compute_consensus_matrix(
                entries, "analysis", [p.codename for p in team]
            ),
        }

        payload, markdown = await self._run_peer_signoff_loop(
            session=session,
            team=team,
            phase="analysis",
            kind="analysis_report",
            round_number=int(session["current_round"]),
            start_summary="Ortak analiz raporu sentezleniyor...",
            ready_prefix="Rapor taslağı hazır",
            system_prompt_builder=lambda cn: build_report_synthesis_system_prompt(cn, str(session.get("language") or "tr")),
            user_prompt_builder=lambda rev_reqs: build_report_synthesis_user_prompt(
                str(target_dir),
                session["task"],
                summary_data,
                user_notes=notes,
                peer_revision_requests=rev_reqs,
            ),
            output_schema=ConsensusReport,
            render_markdown=render_report_markdown,
            user_notes=notes,
            default_error="Failed to synthesize consensus report",
            preferred_scribe=preferred_scribe,
        )

        artifact = await self.db.save_artifact(
            session_id=session_id,
            kind="analysis_report",
            payload=payload,
            markdown=markdown,
        )
        await self.event_bus.publish(
            session_id,
            "artifact_ready",
            {"kind": "analysis_report", "artifact": artifact},
        )
        await self._set_state(session_id, phase="analysis", status="awaiting_approval")
        return artifact

    async def run_planning_cycle(self, session_id: str) -> None:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        report_artifact = await self.db.get_latest_artifact(session_id, "analysis_report")
        if not report_artifact:
            raise ValueError("Cannot start planning without an approved analysis report.")

        team = self._team_from_session(session)
        target_dir = Path(session["target_dir"])
        max_rounds = max(3, int(session["max_rounds"]))
        notes = [n["content"] for n in await self.db.list_user_notes(session_id)]

        try:
            # Plan Round 1: Blind Parallel Proposals
            await self._set_state(session_id, phase="planning", status="running", current_round=1)
            self._reset_live_round(session_id)
            p1_results = await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=persona,
                        target_dir=target_dir,
                        phase="planning",
                        round_number=1,
                        round_type="plan_blind",
                        system_prompt=build_plan_round1_system_prompt(persona.codename, str(session.get("language") or "tr")),
                        user_prompt=build_plan_round1_user_prompt(
                            str(target_dir),
                            session["task"],
                            approved_report=report_artifact["payload"],
                            user_notes=notes,
                        ),
                        output_schema=PlanRound1Output,
                    )
                    for persona in team
                )
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": "planning", "round_number": 1},
            )
            await self._refresh_quotas_and_publish(session_id)

            p1_ok = [e for e in p1_results if e["success"] and e["payload"]]
            if not p1_ok:
                await self._set_state(session_id, phase="planning", status="failed")
                await self.event_bus.publish(
                    session_id,
                    "error",
                    {"message": "All team members failed in Planning Round 1; retry failed entries or adjust team."},
                )
                return

            if len(team) == 1:
                await self._wait_if_paused(session_id)
                await self.synthesize_implementation_plan(session_id)
                return

            # Plan Round 2: Cross-Plan Critique
            await self._wait_if_paused(session_id)
            await self._set_state(session_id, phase="planning", status="running", current_round=2)
            self._reset_live_round(session_id)
            p1_neutral = _strip_provider_metadata(p1_results)
            await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=persona,
                        target_dir=target_dir,
                        phase="planning",
                        round_number=2,
                        round_type="plan_critique",
                        system_prompt=build_plan_round2_system_prompt(persona.codename, str(session.get("language") or "tr")),
                        user_prompt=build_plan_round2_user_prompt(
                            str(target_dir),
                            session["task"],
                            approved_report=report_artifact["payload"],
                            peer_plan_entries=[
                                item for item in p1_neutral if item["codename"] != persona.codename
                            ],
                            user_notes=notes,
                        ),
                        output_schema=PlanRound2Output,
                    )
                    for persona in team
                )
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": "planning", "round_number": 2},
            )
            await self._refresh_quotas_and_publish(session_id)

            # Plan Round 3..max_rounds: Revision
            reached = False
            for rnd in range(3, max_rounds + 1):
                await self._wait_if_paused(session_id)
                rev_results = await self._run_revision_round(session, "planning", rnd)
                all_planning = await self.db.list_entries(session_id, phase="planning")
                if self._check_unanimous_consensus(rev_results) and not self._has_hard_disagreements(
                    all_planning, "planning", [p.codename for p in team]
                ):
                    reached = True
                    break

            if reached:
                await self._wait_if_paused(session_id)
                await self.synthesize_implementation_plan(session_id)
            else:
                await self._set_state(session_id, phase="planning", status="deadlock_review")
        except asyncio.CancelledError:
            await self.mark_stopped(session_id)
            raise
        except Exception as exc:
            await self._set_state(session_id, status="failed")
            await self.event_bus.publish(session_id, "error", {"message": str(exc)})
            raise

    async def synthesize_implementation_plan(
        self,
        session_id: str,
        preferred_scribe: str | None = None,
    ) -> dict[str, Any]:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        report_artifact = await self.db.get_latest_artifact(session_id, "analysis_report")
        if not report_artifact:
            raise ValueError("Missing analysis report artifact.")

        team = self._team_from_session(session)
        target_dir = Path(session["target_dir"])
        entries = await self.db.list_entries(session_id, phase="planning")
        notes = [n["content"] for n in await self.db.list_user_notes(session_id)]
        summary_data = {
            "entries": _compact_blackboard_entries(entries),
            "consensus_matrix": compute_consensus_matrix(
                entries, "planning", [p.codename for p in team]
            ),
        }

        payload, markdown = await self._run_peer_signoff_loop(
            session=session,
            team=team,
            phase="planning",
            kind="implementation_plan",
            round_number=int(session["current_round"]),
            start_summary="Uygulama planı sentezleniyor...",
            ready_prefix="Plan taslağı hazır",
            system_prompt_builder=lambda cn: build_plan_synthesis_system_prompt(cn, str(session.get("language") or "tr")),
            user_prompt_builder=lambda rev_reqs: build_plan_synthesis_user_prompt(
                str(target_dir),
                session["task"],
                approved_report=report_artifact["payload"],
                blackboard_summary=summary_data,
                user_notes=notes,
                peer_revision_requests=rev_reqs,
            ),
            output_schema=FinalImplementationPlan,
            render_markdown=render_plan_markdown,
            user_notes=notes,
            default_error="Failed to synthesize implementation plan",
            preferred_scribe=preferred_scribe,
        )

        artifact = await self.db.save_artifact(
            session_id=session_id,
            kind="implementation_plan",
            payload=payload,
            markdown=markdown,
        )
        await self.event_bus.publish(
            session_id,
            "artifact_ready",
            {"kind": "implementation_plan", "artifact": artifact},
        )
        await self._set_state(session_id, phase="planning", status="completed")
        return artifact

    async def retry_failed_agent(self, session_id: str, entry_id: int) -> dict[str, Any]:
        """Retry a single failed Blackboard entry without re-running the whole round."""
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        entries = await self.db.list_entries(session_id)
        target = next((e for e in entries if e["id"] == entry_id), None)
        if target is None:
            raise ValueError(f"Entry not found: {entry_id}")
        if target["success"]:
            raise ValueError("Yalnızca başarısız kayıtlar tekil olarak yeniden denenebilir.")

        roster = [AgentPersona.model_validate(item) for item in session["team"]]
        persona = next(
            (p for p in roster if p.codename.lower() == target["codename"].lower()),
            None,
        )
        if persona is None:
            raise ValueError(f"Agent persona not found for codename: {target['codename']}")

        phase = target["phase"]
        round_number = int(target["round_number"])
        round_type = target["round_type"]
        target_dir = Path(session["target_dir"])
        phase_entries = [e for e in entries if e["phase"] == phase]
        notes = [
            n["content"]
            for n in await self.db.list_user_notes(
                session_id,
                phase=phase if phase == "analysis" else None,
            )
        ]

        if round_type == "blind_review":
            extra_dirs = [Path(p) for p in (session.get("allowed_extra_dirs") or [])]
            prescan_summary = await asyncio.to_thread(
                prescan_repository, target_dir, 50, extra_dirs
            )
            sys_prompt = build_round1_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_round1_user_prompt(
                str(target_dir),
                session["task"],
                persona_codename=persona.codename,
                prescan_summary=prescan_summary,
            )
            schema: type[Any] = Round1Output
        elif round_type == "cross_critique":
            r1_neutral = _strip_provider_metadata(
                [e for e in phase_entries if e["round_type"] == "blind_review" and e["success"]]
            )
            sys_prompt = build_round2_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_round2_user_prompt(
                str(target_dir),
                session["task"],
                peer_round1_entries=[i for i in r1_neutral if i["codename"] != persona.codename],
                user_notes=notes,
            )
            schema = Round2Output
        elif round_type == "revision":
            own_map = self._latest_findings_by_agent(phase_entries)
            sys_prompt = build_revision_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_revision_user_prompt(
                str(target_dir),
                session["task"],
                own_findings=own_map.get(persona.codename, []),
                critiques_received=self._critiques_for_agent(phase_entries, "analysis", persona.codename),
                user_notes=notes,
                round_number=round_number,
                peer_latest_updates=self._peer_latest_updates(phase_entries, "analysis", persona.codename),
            )
            schema = RevisionOutput
        elif round_type == "plan_blind":
            report_art = await self.db.get_latest_artifact(session_id, "analysis_report")
            if not report_art:
                raise ValueError("Missing analysis report artifact.")
            sys_prompt = build_plan_round1_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_plan_round1_user_prompt(
                str(target_dir),
                session["task"],
                approved_report=report_art["payload"],
                user_notes=notes,
            )
            schema = PlanRound1Output
        elif round_type == "plan_critique":
            report_art = await self.db.get_latest_artifact(session_id, "analysis_report")
            if not report_art:
                raise ValueError("Missing analysis report artifact.")
            p1_neutral = _strip_provider_metadata(
                [e for e in phase_entries if e["round_type"] == "plan_blind" and e["success"]]
            )
            sys_prompt = build_plan_round2_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_plan_round2_user_prompt(
                str(target_dir),
                session["task"],
                approved_report=report_art["payload"],
                peer_plan_entries=[i for i in p1_neutral if i["codename"] != persona.codename],
                user_notes=notes,
            )
            schema = PlanRound2Output
        elif round_type == "plan_revision":
            own_map = self._latest_steps_by_agent(phase_entries)
            sys_prompt = build_plan_revision_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_plan_revision_user_prompt(
                str(target_dir),
                session["task"],
                own_steps=own_map.get(persona.codename, []),
                critiques_received=self._critiques_for_agent(phase_entries, "planning", persona.codename),
                user_notes=notes,
                round_number=round_number,
                peer_latest_updates=self._peer_latest_updates(phase_entries, "planning", persona.codename),
            )
            schema = PlanRevisionOutput
        elif round_type == "playbook_blind":
            report_art = await self.db.get_latest_artifact(session_id, "analysis_report")
            plan_art = await self.db.get_latest_artifact(session_id, "implementation_plan")
            if not report_art or not plan_art:
                raise ValueError("Missing analysis report or implementation plan artifact.")
            sys_prompt = build_playbook_round1_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_playbook_round1_user_prompt(
                str(target_dir),
                session["task"],
                approved_report=report_art["payload"],
                approved_plan=plan_art["payload"],
                user_notes=notes,
            )
            schema = PlaybookRound1Output
        elif round_type == "playbook_critique":
            report_art = await self.db.get_latest_artifact(session_id, "analysis_report")
            plan_art = await self.db.get_latest_artifact(session_id, "implementation_plan")
            if not report_art or not plan_art:
                raise ValueError("Missing analysis report or implementation plan artifact.")
            pb1_neutral = _strip_provider_metadata(
                [e for e in phase_entries if e["round_type"] == "playbook_blind" and e["success"]]
            )
            sys_prompt = build_playbook_round2_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_playbook_round2_user_prompt(
                str(target_dir),
                session["task"],
                approved_report=report_art["payload"],
                approved_plan=plan_art["payload"],
                peer_playbook_entries=[i for i in pb1_neutral if i["codename"] != persona.codename],
                user_notes=notes,
            )
            schema = PlaybookRound2Output
        elif round_type == "playbook_revision":
            own_pb = self._latest_playbook_by_agent(phase_entries)
            sys_prompt = build_playbook_revision_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_playbook_revision_user_prompt(
                str(target_dir),
                session["task"],
                own_playbook=own_pb.get(persona.codename, {}),
                critiques_received=self._critiques_for_agent(phase_entries, "playbook", persona.codename),
                user_notes=notes,
                round_number=round_number,
                peer_latest_updates=self._peer_latest_updates(phase_entries, "playbook", persona.codename),
            )
            schema = PlaybookRevisionOutput
        elif round_type == "disagreement_resolution":
            team_codenames = [p.codename for p in roster if p.enabled]
            matrix = compute_consensus_matrix(phase_entries, phase, team_codenames)
            positive = {"OWNER", "AGREE", "ACCEPTED", "REVISED", "DEFENDED_WITH_EVIDENCE"}
            topics = [
                {
                    "topic_id": row["id"],
                    "topic_title": row["title"],
                    "owner": row["owner"],
                    "stances": row["stances"],
                }
                for row in matrix["rows"]
                if not all(row["stances"].get(cn, "PENDING") in positive for cn in team_codenames)
            ] or [{"topic_id": "ALL-REVIEW", "topic_title": "Hibrit sentez", "owner": "Team", "stances": {}}]
            sys_prompt = build_disagreement_resolution_system_prompt(persona.codename, str(session.get("language") or "tr"))
            usr_prompt = build_disagreement_resolution_user_prompt(
                str(target_dir),
                session["task"],
                phase=phase,
                unresolved_topics=topics,
                user_notes=notes,
            )
            schema = DisagreementResolutionOutput
        else:
            raise ValueError(f"Unsupported retry round_type: {round_type}")

        prev_status = session["status"]
        try:
            await self._set_state(session_id, phase=phase, status="running")
            self._reset_live_round(session_id)
            new_entry = await self._run_agent(
                session_id=session_id,
                persona=persona,
                target_dir=target_dir,
                phase=phase,
                round_number=round_number,
                round_type=round_type,
                system_prompt=sys_prompt,
                user_prompt=usr_prompt,
                output_schema=schema,
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": phase, "round_number": round_number, "retried_entry_id": entry_id},
            )
            await self._refresh_quotas_and_publish(session_id)
            restored = (
                prev_status
                if prev_status in {"awaiting_approval", "completed", "deadlock_review"}
                else "deadlock_review"
            )
            await self._set_state(session_id, phase=phase, status=restored)
            return new_entry
        except asyncio.CancelledError:
            await self.mark_stopped(session_id)
            raise
        except Exception as exc:
            await self._set_state(session_id, status="failed")
            await self.event_bus.publish(session_id, "error", {"message": str(exc)})
            raise

    async def run_disagreement_resolution_round(self, session_id: str) -> None:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        phase = session["phase"]
        team = self._team_from_session(session)
        team_codenames = [p.codename for p in team]
        target_dir = Path(session["target_dir"])
        entries = await self.db.list_entries(session_id, phase=phase)
        notes = [n["content"] for n in await self.db.list_user_notes(session_id)]

        matrix = compute_consensus_matrix(entries, phase, team_codenames)
        positive = {"OWNER", "AGREE", "ACCEPTED", "REVISED", "DEFENDED_WITH_EVIDENCE"}
        unresolved_topics: list[dict[str, Any]] = []
        for row in matrix["rows"]:
            if not all(row["stances"].get(cn, "PENDING") in positive for cn in team_codenames):
                unresolved_topics.append({
                    "topic_id": row["id"],
                    "topic_title": row["title"],
                    "owner": row["owner"],
                    "stances": row["stances"],
                })

        if phase == "analysis":
            report_art = await self.db.get_latest_artifact(session_id, "analysis_report")
            if report_art:
                for idx, txt in enumerate(report_art["payload"].get("unresolved_disagreements", []), start=1):
                    unresolved_topics.append({
                        "topic_id": f"UNRES-{idx:02d}",
                        "topic_title": txt,
                        "owner": "Team",
                        "stances": {cn: "DISAGREE" for cn in team_codenames},
                    })

        if not unresolved_topics:
            unresolved_topics = [
                {
                    "topic_id": "ALL-REVIEW",
                    "topic_title": "Mevcut bulgu ve önerilerin hibrit sentezi",
                    "owner": "Team",
                    "stances": {cn: "PARTIALLY_AGREE" for cn in team_codenames},
                }
            ]

        next_round = int(session["current_round"]) + 1
        try:
            await self._set_state(session_id, phase=phase, status="running", current_round=next_round)
            self._reset_live_round(session_id)

            results = await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=persona,
                        target_dir=target_dir,
                        phase=phase,
                        round_number=next_round,
                        round_type="disagreement_resolution",
                        system_prompt=build_disagreement_resolution_system_prompt(persona.codename, str(session.get("language") or "tr")),
                        user_prompt=build_disagreement_resolution_user_prompt(
                            str(target_dir),
                            session["task"],
                            phase=phase,
                            unresolved_topics=unresolved_topics,
                            user_notes=notes,
                        ),
                        output_schema=DisagreementResolutionOutput,
                    )
                    for persona in team
                )
            )
            successful = [e for e in results if e["success"] and e["payload"]]
            all_ready = (
                bool(results)
                and len(successful) == len(results)
                and all(
                    bool(e["payload"].get("ready_for_consensus"))
                    and not e["payload"].get("remaining_blockers")
                    for e in successful
                )
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": phase, "round_number": next_round, "consensus": all_ready},
            )
            await self._refresh_quotas_and_publish(session_id)
            if all_ready:
                await self._wait_if_paused(session_id)
                if phase == "analysis":
                    await self.synthesize_analysis_report(session_id)
                elif phase == "planning":
                    await self.synthesize_implementation_plan(session_id)
                else:
                    await self.synthesize_project_playbook(session_id)
            else:
                await self._set_state(session_id, phase=phase, status="deadlock_review")
        except asyncio.CancelledError:
            await self.mark_stopped(session_id)
            raise
        except Exception as exc:
            await self._set_state(session_id, status="failed")
            await self.event_bus.publish(session_id, "error", {"message": str(exc)})
            raise

    # --- Phase 3: Collaborative Project Playbook ---

    async def run_playbook_cycle(self, session_id: str) -> None:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        report_artifact = await self.db.get_latest_artifact(session_id, "analysis_report")
        plan_artifact = await self.db.get_latest_artifact(session_id, "implementation_plan")
        if not report_artifact or not plan_artifact:
            raise ValueError(
                "Cannot start Playbook phase without approved analysis report and implementation plan."
            )

        team = self._team_from_session(session)
        target_dir = Path(session["target_dir"])
        max_rounds = max(3, int(session["max_rounds"]))
        notes = [n["content"] for n in await self.db.list_user_notes(session_id)]

        try:
            # Playbook Round 1: Blind Parallel Proposals
            await self._set_state(session_id, phase="playbook", status="running", current_round=1)
            self._reset_live_round(session_id)
            pb1_results = await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=persona,
                        target_dir=target_dir,
                        phase="playbook",
                        round_number=1,
                        round_type="playbook_blind",
                        system_prompt=build_playbook_round1_system_prompt(persona.codename, str(session.get("language") or "tr")),
                        user_prompt=build_playbook_round1_user_prompt(
                            str(target_dir),
                            session["task"],
                            approved_report=report_artifact["payload"],
                            approved_plan=plan_artifact["payload"],
                            user_notes=notes,
                        ),
                        output_schema=PlaybookRound1Output,
                    )
                    for persona in team
                )
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": "playbook", "round_number": 1},
            )
            await self._refresh_quotas_and_publish(session_id)

            pb1_ok = [e for e in pb1_results if e["success"] and e["payload"]]
            if not pb1_ok:
                await self._set_state(session_id, phase="playbook", status="failed")
                await self.event_bus.publish(
                    session_id,
                    "error",
                    {"message": "All team members failed in Playbook Round 1; retry failed entries or adjust team."},
                )
                return

            if len(team) == 1:
                await self._wait_if_paused(session_id)
                await self.synthesize_project_playbook(session_id)
                return

            # Playbook Round 2: Cross-Playbook Critique
            await self._wait_if_paused(session_id)
            await self._set_state(session_id, phase="playbook", status="running", current_round=2)
            self._reset_live_round(session_id)
            pb1_neutral = _strip_provider_metadata(pb1_results)
            await asyncio.gather(
                *(
                    self._run_agent(
                        session_id=session_id,
                        persona=persona,
                        target_dir=target_dir,
                        phase="playbook",
                        round_number=2,
                        round_type="playbook_critique",
                        system_prompt=build_playbook_round2_system_prompt(persona.codename, str(session.get("language") or "tr")),
                        user_prompt=build_playbook_round2_user_prompt(
                            str(target_dir),
                            session["task"],
                            approved_report=report_artifact["payload"],
                            approved_plan=plan_artifact["payload"],
                            peer_playbook_entries=[
                                item for item in pb1_neutral if item["codename"] != persona.codename
                            ],
                            user_notes=notes,
                        ),
                        output_schema=PlaybookRound2Output,
                    )
                    for persona in team
                )
            )
            await self.event_bus.publish(
                session_id,
                "round_completed",
                {"phase": "playbook", "round_number": 2},
            )
            await self._refresh_quotas_and_publish(session_id)

            # Playbook Round 3..max_rounds: Defense & Revision
            reached = False
            for rnd in range(3, max_rounds + 1):
                await self._wait_if_paused(session_id)
                rev_results = await self._run_revision_round(session, "playbook", rnd)
                all_playbook = await self.db.list_entries(session_id, phase="playbook")
                if self._check_unanimous_consensus(rev_results) and not self._has_hard_disagreements(
                    all_playbook, "playbook", [p.codename for p in team]
                ):
                    reached = True
                    break

            if reached:
                await self._wait_if_paused(session_id)
                await self.synthesize_project_playbook(session_id)
            else:
                await self._set_state(session_id, phase="playbook", status="deadlock_review")
        except asyncio.CancelledError:
            await self.mark_stopped(session_id)
            raise
        except Exception as exc:
            await self._set_state(session_id, status="failed")
            await self.event_bus.publish(session_id, "error", {"message": str(exc)})
            raise

    async def synthesize_project_playbook(
        self,
        session_id: str,
        preferred_scribe: str | None = None,
    ) -> dict[str, Any]:
        session = await self.db.get_session(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")
        report_artifact = await self.db.get_latest_artifact(session_id, "analysis_report")
        plan_artifact = await self.db.get_latest_artifact(session_id, "implementation_plan")
        if not report_artifact or not plan_artifact:
            raise ValueError("Missing analysis report or implementation plan artifact.")

        team = self._team_from_session(session)
        target_dir = Path(session["target_dir"])
        entries = await self.db.list_entries(session_id, phase="playbook")
        notes = [n["content"] for n in await self.db.list_user_notes(session_id)]
        summary_data = {
            "entries": _compact_blackboard_entries(entries),
            "consensus_matrix": compute_consensus_matrix(
                entries, "playbook", [p.codename for p in team]
            ),
        }

        payload, markdown = await self._run_peer_signoff_loop(
            session=session,
            team=team,
            phase="playbook",
            kind="project_playbook",
            round_number=int(session["current_round"]),
            start_summary="Proje kiti (task, checklist, teknoloji, kurallar & skiller) sentezleniyor...",
            ready_prefix="Proje kiti taslağı hazır",
            system_prompt_builder=lambda cn: build_playbook_synthesis_system_prompt(cn, str(session.get("language") or "tr")),
            user_prompt_builder=lambda rev_reqs: build_playbook_synthesis_user_prompt(
                str(target_dir),
                session["task"],
                approved_report=report_artifact["payload"],
                approved_plan=plan_artifact["payload"],
                blackboard_summary=summary_data,
                user_notes=notes,
                peer_revision_requests=rev_reqs,
            ),
            output_schema=FinalProjectPlaybook,
            render_markdown=render_playbook_markdown,
            user_notes=notes,
            default_error="Failed to synthesize project playbook",
            preferred_scribe=preferred_scribe,
        )

        artifact = await self.db.save_artifact(
            session_id=session_id,
            kind="project_playbook",
            payload=payload,
            markdown=markdown,
        )
        await self.event_bus.publish(
            session_id,
            "artifact_ready",
            {"kind": "project_playbook", "artifact": artifact},
        )
        await self._set_state(session_id, phase="playbook", status="completed")
        return artifact
