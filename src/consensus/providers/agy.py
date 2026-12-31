"""Antigravity CLI (`agy`) read-only structured adapter with live NDJSON progress streaming."""

from __future__ import annotations

import asyncio
import json
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from consensus.config import find_agy_bin
from consensus.mcp_readonly import ReadOnlyRepoServer
from consensus.providers.base import (
    AuthStatus,
    ModelProvider,
    ProgressEvent,
    QuotaSnapshot,
    RunRequest,
    RunResult,
    UsageMetrics,
    build_windows_cmd,
    emit_progress,
    extract_json_payload,
    run_subprocess,
    run_subprocess_streaming,
)
from consensus.schemas import export_strict_json_schema

_AGY_DEFAULT_CONTEXT_WINDOW = 1_000_000
_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z")


def _parse_agy_quota(output: str) -> QuotaSnapshot | None:
    five_pct: float | None = None
    five_reset: str | None = None
    week_pct: float | None = None
    week_reset: str | None = None

    for line in output.splitlines():
        if "gemini" not in line.lower():
            continue
        low = line.lower()
        pct_match = _PCT_RE.search(line)
        iso_match = _ISO_RE.search(line)
        if "five hour" in low or "5 hour" in low:
            if pct_match:
                five_pct = float(pct_match.group(1))
            if iso_match:
                five_reset = iso_match.group(0)
        elif "weekly" in low:
            if pct_match:
                week_pct = float(pct_match.group(1))
            if iso_match:
                week_reset = iso_match.group(0)

    if five_pct is None and week_pct is None:
        return None
    return QuotaSnapshot(
        provider="agy",
        five_hour_remaining_pct=five_pct,
        five_hour_resets_at=five_reset,
        weekly_remaining_pct=week_pct,
        weekly_resets_at=week_reset,
        source="agy_usage",
        updated_at=datetime.now(timezone.utc).isoformat(),
    )


def _shorten_target(raw: str) -> str:
    text = raw.strip()
    if not text:
        return ""
    norm = text.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if len(parts) >= 2 and (":" in parts[0] or norm.startswith("/")):
        return "/".join(parts[-2:])
    return text[:80]


def _unwrap_agy_event(obj: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Unwrap agy stream-json envelopes like {'event': 'result', 'result': {...}}."""
    ev_type = str(obj.get("event") or obj.get("type") or "").lower()
    if ev_type == "result" and isinstance(obj.get("result"), dict):
        return ev_type, obj["result"]
    if ev_type == "step_update" and isinstance(obj.get("step_update"), dict):
        return ev_type, obj["step_update"]
    for key in ("data", "payload", "step"):
        nested = obj.get(key)
        if isinstance(nested, dict) and ev_type in {"tool_call", "tool_use", "step", "thinking", "thought"}:
            return ev_type, nested
    return ev_type, obj


def _find_agy_result_envelope(stdout: str) -> dict[str, Any] | None:
    stripped = stdout.strip()
    if not stripped:
        return None
    try:
        envelope = json.loads(stripped)
        if isinstance(envelope, dict):
            _, unwrapped = _unwrap_agy_event(envelope)
            return unwrapped
    except json.JSONDecodeError:
        pass

    # NDJSON stream-json: scan in reverse for {"event": "result", "result": {...}} or status=SUCCESS.
    last_dict: dict[str, Any] | None = None
    for line in reversed(stripped.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        ev_type, unwrapped = _unwrap_agy_event(obj)
        if last_dict is None:
            last_dict = unwrapped
        if (
            ev_type == "result"
            or unwrapped.get("status") == "SUCCESS"
            or (isinstance(unwrapped.get("response"), str) and unwrapped.get("response").strip())
        ):
            return unwrapped
    return last_dict


def _extract_agy_stream_events(line: str, codename: str) -> list[ProgressEvent]:
    stripped = line.strip()
    if not stripped.startswith("{"):
        return []
    try:
        obj = json.loads(stripped)
    except json.JSONDecodeError:
        return []
    if not isinstance(obj, dict):
        return []

    ev_type, inner = _unwrap_agy_event(obj)
    events: list[ProgressEvent] = []

    if ev_type == "step_update":
        step_type = str(inner.get("step_type") or "").lower()
        state = str(inner.get("state") or "").upper()
        if "compact" in step_type:
            events.append(
                ProgressEvent(codename=codename, kind="compaction", summary="Context sıkıştırıldı")
            )
        elif step_type == "tool" and state == "ACTIVE":
            tool_info = inner.get("tool_info") if isinstance(inner.get("tool_info"), dict) else {}
            tool_name = str(inner.get("tool_name") or tool_info.get("name") or "tool")
            params = tool_info.get("parameters") if isinstance(tool_info.get("parameters"), dict) else {}
            raw_target = str(
                params.get("Path")
                or params.get("path")
                or params.get("file_path")
                or params.get("query")
                or params.get("Pattern")
                or ""
            )
            short = _shorten_target(raw_target)
            summary = f"{tool_name}: {short}" if short else f"Araç: {tool_name}"
            events.append(ProgressEvent(codename=codename, kind="tool_call", summary=summary))
        elif step_type == "agent_response" and state == "DONE":
            step_idx = inner.get("step_index")
            dur = inner.get("duration_seconds")
            usage = inner.get("usage") if isinstance(inner.get("usage"), dict) else {}
            tok_parts: list[str] = []
            if usage.get("thinking_tokens"):
                tok_parts.append(f"🧠 {int(usage['thinking_tokens'])}")
            if usage.get("input_tokens"):
                tok_parts.append(f"{int(usage['input_tokens']) / 1000:.1f}k tok")
            suffix = f" ({dur:.1f}s)" if isinstance(dur, (int, float)) else ""
            extra = f" · {' · '.join(tok_parts)}" if tok_parts else ""
            label = f"Adım #{step_idx} tamamlandı{suffix}{extra}" if step_idx is not None else f"Düşünme adımı tamamlandı{suffix}{extra}"
            events.append(ProgressEvent(codename=codename, kind="thinking", summary=label))
        return events

    if "compact" in ev_type:
        events.append(ProgressEvent(codename=codename, kind="compaction", summary="Context sıkıştırıldı"))
    elif "tool_call" in ev_type or "tool_use" in ev_type or isinstance(inner.get("tool_call"), dict):
        tc = inner.get("tool_call") if isinstance(inner.get("tool_call"), dict) else inner
        name = str(tc.get("name") or tc.get("tool") or tc.get("tool_name") or "tool")
        args = tc.get("args") or tc.get("arguments") or tc.get("input") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        target = (
            args.get("Path")
            or args.get("path")
            or args.get("file_path")
            or args.get("query")
            or ""
        )
        summary = f"{name}: {str(target)[:80]}" if target else f"Araç: {name}"
        events.append(ProgressEvent(codename=codename, kind="tool_call", summary=summary))
    elif "think" in ev_type or "thought" in ev_type:
        text = str(
            inner.get("text")
            or inner.get("delta")
            or inner.get("thought")
            or inner.get("thinking")
            or ""
        ).strip().replace("\n", " ")
        preview = text[:90] + ("…" if len(text) > 90 else "")
        events.append(
            ProgressEvent(codename=codename, kind="thinking", summary=preview or "Akıl yürütüyor...")
        )
    elif ev_type == "result" or inner.get("status") == "SUCCESS":
        usage = inner.get("usage")
        if isinstance(usage, dict) and usage.get("total_tokens"):
            total = int(usage["total_tokens"])
            events.append(
                ProgressEvent(
                    codename=codename,
                    kind="usage",
                    summary=f"Yapılandırılmış çıktı hazır ({total / 1000:.1f}k tok)",
                )
            )
        else:
            events.append(
                ProgressEvent(codename=codename, kind="usage", summary="Yapılandırılmış çıktı hazır")
            )
    elif ev_type in {"init", "start", "turn_start"}:
        events.append(ProgressEvent(codename=codename, kind="status", summary="Oturum başlatıldı"))
    elif isinstance(inner.get("response"), str) and inner.get("response").strip():
        events.append(
            ProgressEvent(codename=codename, kind="message", summary="Yanıt oluşturuluyor...")
        )

    return events


def _parse_agy_usage(stdout: str) -> UsageMetrics | None:
    envelope = _find_agy_result_envelope(stdout)
    if not envelope:
        return None

    usage = envelope.get("usage")
    if not isinstance(usage, dict):
        return None

    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    thinking = int(usage.get("thinking_tokens") or 0)
    cache_read = int(usage.get("cache_read_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (input_tokens + output_tokens))
    context_window = int(envelope.get("context_window") or _AGY_DEFAULT_CONTEXT_WINDOW)
    fill_pct = (
        min(100.0, round(100.0 * input_tokens / context_window, 1))
        if context_window > 0
        else None
    )
    compaction_count = int(envelope.get("compaction_count") or (1 if envelope.get("compacted") else 0))

    return UsageMetrics(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read,
        cache_creation_tokens=0,
        thinking_tokens=thinking,
        total_tokens=total_tokens,
        context_window=context_window,
        context_fill_pct=fill_pct,
        num_turns=int(envelope.get("num_turns") or 1),
        compacted=compaction_count > 0,
        compaction_count=compaction_count,
        cost_usd=None,
    )


def _extract_agy_candidate(stdout: str, schema_cls: type[Any]) -> dict[str, Any]:
    """Try envelope extraction first, then scan all NDJSON stream lines for valid schema output."""
    envelope = _find_agy_result_envelope(stdout)
    candidate = json.dumps(envelope) if envelope is not None else stdout
    try:
        return extract_json_payload(candidate, schema_cls)
    except ValueError as first_err:
        for line in reversed(stdout.splitlines()):
            stripped = line.strip()
            if not stripped.startswith("{"):
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            _, inner = _unwrap_agy_event(obj)
            for key in ("structured_output", "response", "content", "text", "result"):
                val = inner.get(key)
                if val is None or val == "":
                    continue
                try:
                    raw = val if isinstance(val, str) else json.dumps(val)
                    return extract_json_payload(raw, schema_cls)
                except ValueError:
                    continue
        raise first_err


class AgyCliProvider(ModelProvider):
    provider_kind = "agy"

    def __init__(self, binary_path: str | None = None) -> None:
        self._binary_override = binary_path

    def _binary(self) -> str | None:
        return self._binary_override if self._binary_override is not None else find_agy_bin()

    def build_command(
        self,
        binary: str,
        request: RunRequest,
        schema_path: Path,
        prompt: str = "",  # noqa: ARG002 - sent over stdin via stream-json
    ) -> list[str]:
        args = [
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--json-schema",
            str(schema_path),
            "--mode",
            "plan",
            "--sandbox",
        ]
        if request.persona.model:
            args.extend(["--model", request.persona.model])
        if request.persona.effort:
            args.extend(["--effort", request.persona.effort])
        return build_windows_cmd(binary, args)

    async def check_auth(self) -> AuthStatus:
        binary = self._binary()
        if not binary:
            return AuthStatus(
                provider="agy",
                binary_path=None,
                authenticated=False,
                detail="agy binary not found",
            )
        cmd = build_windows_cmd(binary, ["usage"])
        try:
            rc, stdout, stderr = await run_subprocess(
                cmd,
                timeout_seconds=15,
                strip_env_vars=("GEMINI_API_KEY",),
            )
        except Exception as exc:
            return AuthStatus(
                provider="agy",
                binary_path=binary,
                authenticated=False,
                detail=f"auth check failed: {exc}",
            )

        combined = f"{stdout}\n{stderr}".strip()
        lower = combined.lower()
        authenticated = rc == 0 and (
            "not logged in" not in lower
            and "sign in" not in lower
            and "unauthenticated" not in lower
        )
        return AuthStatus(
            provider="agy",
            binary_path=binary,
            authenticated=authenticated,
            detail=combined[:300] or f"exit code {rc}",
        )

    async def fetch_quota(self) -> QuotaSnapshot | None:
        binary = self._binary()
        if not binary:
            return None
        cmd = build_windows_cmd(binary, ["usage"])
        try:
            rc, stdout, _ = await run_subprocess(
                cmd,
                timeout_seconds=15,
                strip_env_vars=("GEMINI_API_KEY",),
            )
        except Exception:
            return None
        if rc != 0:
            return None
        return _parse_agy_quota(stdout)

    async def run(self, request: RunRequest) -> RunResult:
        started = time.monotonic()
        binary = self._binary()
        if not binary:
            return RunResult(
                codename=request.persona.codename,
                provider="agy",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - started,
                error="agy binary not found",
            )

        async def _on_line(line: str) -> None:
            for ev in _extract_agy_stream_events(line, request.persona.codename):
                await emit_progress(request.on_progress, ev)

        def _list_repo_files() -> str:
            return ReadOnlyRepoServer(
                request.target_dir,
                extra_roots=request.allowed_extra_dirs,
            ).list_files(max_files=200)

        file_listing = await asyncio.to_thread(_list_repo_files)
        extra_note = (
            "\nExplicitly approved extra directories (read-only): "
            + ", ".join(str(p) for p in request.allowed_extra_dirs)
            if request.allowed_extra_dirs
            else ""
        )
        tool_guidance = (
            "Tool constraint for this read-only session: Do NOT write, create, modify, or delete "
            "any file in the repository, and do NOT run shell/terminal commands. "
            "Do NOT read or inspect any .md, .mdx, or .markdown files (README, design docs, plans, "
            "or agent instruction markdown files). Analyze ONLY the non-markdown source and config "
            "files listed below using file-reading tools (e.g., read_file). "
            "Do NOT inspect files outside the allowed repository directories."
            f"{extra_note}\n"
            f"Repository files:\n{file_listing}"
        )
        combined_prompt = f"{request.system_prompt}\n\n{tool_guidance}\n\n---\n\n{request.user_prompt}"
        schema_dict = export_strict_json_schema(request.output_schema)

        stdin_payload = (
            json.dumps(
                {"event": "user", "message": {"content": combined_prompt}},
                ensure_ascii=False,
            )
            + "\n"
        )
        stdout = ""
        stderr = ""
        rc = -1
        last_parse_err: ValueError | None = None

        with tempfile.TemporaryDirectory(prefix="consensus_agy_") as tmpdir:
            schema_path = Path(tmpdir) / "schema.json"
            schema_path.write_text(json.dumps(schema_dict), encoding="utf-8")
            cmd = self.build_command(binary, request, schema_path)

            for attempt in range(2):
                if attempt == 1:
                    await emit_progress(
                        request.on_progress,
                        ProgressEvent(
                            codename=request.persona.codename,
                            kind="status",
                            summary="Boş yanıt alındı, yeniden deneniyor...",
                        ),
                    )
                try:
                    rc, stdout, stderr = await run_subprocess_streaming(
                        cmd,
                        cwd=request.target_dir,
                        stdin_text=stdin_payload,
                        timeout_seconds=request.timeout_seconds,
                        idle_timeout_seconds=request.idle_timeout_seconds,
                        strip_env_vars=("GEMINI_API_KEY",),
                        on_stdout_line=_on_line,
                    )
                except Exception as exc:
                    return RunResult(
                        codename=request.persona.codename,
                        provider="agy",
                        model=request.persona.model,
                        success=False,
                        parsed_output=None,
                        raw_stdout="",
                        raw_stderr="",
                        duration_seconds=time.monotonic() - started,
                        error=str(exc),
                    )

                if rc != 0:
                    break
                try:
                    parsed = _extract_agy_candidate(stdout, request.output_schema)
                    return RunResult(
                        codename=request.persona.codename,
                        provider="agy",
                        model=request.persona.model,
                        success=True,
                        parsed_output=parsed,
                        raw_stdout=stdout,
                        raw_stderr=stderr,
                        duration_seconds=time.monotonic() - started,
                        usage=_parse_agy_usage(stdout),
                    )
                except ValueError as exc:
                    last_parse_err = exc
                    env = _find_agy_result_envelope(stdout)
                    is_empty_success = (
                        env is not None
                        and env.get("status") == "SUCCESS"
                        and not str(env.get("response") or "").strip()
                    )
                    if is_empty_success and attempt == 0:
                        continue
                    break

        usage = _parse_agy_usage(stdout)
        duration = time.monotonic() - started
        if rc != 0:
            err_detail = stderr.strip()
            if not err_detail:
                for line in reversed(stdout.splitlines()):
                    s = line.strip()
                    if not s:
                        continue
                    if s.startswith("{"):
                        try:
                            obj = json.loads(s)
                            if isinstance(obj, dict):
                                _, inner = _unwrap_agy_event(obj)
                                candidate = inner.get("error") or inner.get("message") or inner.get("response")
                                if candidate:
                                    err_detail = str(candidate).strip()
                                    break
                        except json.JSONDecodeError:
                            pass
                    err_detail = s
                    break
            low_err = err_detail.lower()
            if any(m in low_err for m in ("usage limit", "rate limit", "quota", "too many requests", "limit exceeded", "429")):
                err_detail = f"Limit doldu: {err_detail}"
            return RunResult(
                codename=request.persona.codename,
                provider="agy",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=stdout,
                raw_stderr=stderr,
                duration_seconds=duration,
                error=f"agy exited with code {rc}: {err_detail[:400]}",
                usage=usage,
            )

        return RunResult(
            codename=request.persona.codename,
            provider="agy",
            model=request.persona.model,
            success=False,
            parsed_output=None,
            raw_stdout=stdout,
            raw_stderr=stderr,
            duration_seconds=duration,
            error=str(last_parse_err or "Failed to extract valid JSON output from agy"),
            usage=usage,
        )
