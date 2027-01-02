"""Claude Code CLI read-only structured adapter with live NDJSON progress streaming."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

from consensus.config import AgentPersona, find_claude_bin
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


def _parse_claude_quota(stdout: str) -> QuotaSnapshot | None:
    latest: QuotaSnapshot | None = None
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{") or "rate_limit_event" not in line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict) or obj.get("type") != "rate_limit_event":
            continue
        info = obj.get("rate_limit_info")
        if not isinstance(info, dict):
            continue
        windows = info.get("unifiedWindows")
        if not isinstance(windows, dict):
            continue

        five_pct: float | None = None
        five_reset: str | None = None
        week_pct: float | None = None
        week_reset: str | None = None

        five = windows.get("five_hour")
        if isinstance(five, dict) and five.get("utilization") is not None:
            five_pct = round(max(0.0, (1.0 - float(five["utilization"])) * 100.0), 1)
            if isinstance(five.get("resetsAt"), (int, float)):
                five_reset = datetime.fromtimestamp(five["resetsAt"], tz=timezone.utc).isoformat()

        seven = windows.get("seven_day")
        if isinstance(seven, dict) and seven.get("utilization") is not None:
            week_pct = round(max(0.0, (1.0 - float(seven["utilization"])) * 100.0), 1)
            if isinstance(seven.get("resetsAt"), (int, float)):
                week_reset = datetime.fromtimestamp(seven["resetsAt"], tz=timezone.utc).isoformat()

        if five_pct is not None or week_pct is not None:
            latest = QuotaSnapshot(
                provider="claude",
                five_hour_remaining_pct=five_pct,
                five_hour_resets_at=five_reset,
                weekly_remaining_pct=week_pct,
                weekly_resets_at=week_reset,
                source="claude_rate_limit_event",
                updated_at=datetime.now(timezone.utc).isoformat(),
            )
    return latest


def _find_claude_result_envelope(stdout: str) -> dict[str, Any] | None:
    stripped = stdout.strip()
    if not stripped:
        return None
    try:
        envelope = json.loads(stripped)
        if isinstance(envelope, dict):
            return envelope
    except json.JSONDecodeError:
        pass

    # NDJSON stream-json fallback: scan lines in reverse for the final "result" event.
    for line in reversed(stripped.splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("type") == "result":
            return obj
    return None


def _parse_claude_usage(stdout: str) -> UsageMetrics | None:
    envelope = _find_claude_result_envelope(stdout)
    if not envelope:
        return None

    usage_raw = envelope.get("usage")
    model_usage_raw = envelope.get("modelUsage")
    if not isinstance(usage_raw, dict) and not isinstance(model_usage_raw, dict):
        return None

    usage_dict = usage_raw if isinstance(usage_raw, dict) else {}
    input_tokens = int(usage_dict.get("input_tokens") or 0)
    output_tokens = int(usage_dict.get("output_tokens") or 0)
    cache_read = int(usage_dict.get("cache_read_input_tokens") or 0)
    cache_create = int(usage_dict.get("cache_creation_input_tokens") or 0)
    out_details = usage_dict.get("output_tokens_details")
    thinking = int(out_details.get("thinking_tokens") or 0) if isinstance(out_details, dict) else 0

    context_window: int | None = None
    cost_usd: float | None = (
        float(envelope["total_cost_usd"])
        if envelope.get("total_cost_usd") is not None
        else None
    )

    if isinstance(model_usage_raw, dict) and model_usage_raw:
        first_model = next(iter(model_usage_raw.values()))
        if isinstance(first_model, dict):
            if first_model.get("contextWindow"):
                context_window = int(first_model["contextWindow"])
            if not thinking and first_model.get("thinkingTokens"):
                thinking = int(first_model["thinkingTokens"])
            if cost_usd is None and first_model.get("costUSD") is not None:
                cost_usd = float(first_model["costUSD"])
            if not input_tokens and first_model.get("inputTokens"):
                input_tokens = int(first_model["inputTokens"])
            if not output_tokens and first_model.get("outputTokens"):
                output_tokens = int(first_model["outputTokens"])
            if not cache_read and first_model.get("cacheReadInputTokens"):
                cache_read = int(first_model["cacheReadInputTokens"])
            if not cache_create and first_model.get("cacheCreationInputTokens"):
                cache_create = int(first_model["cacheCreationInputTokens"])

    prompt_total = input_tokens + cache_read + cache_create
    total_tokens = prompt_total + output_tokens
    last_turn_prompt = 0
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{") or '"assistant"' not in line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("type") == "assistant":
            msg = obj.get("message")
            msg_usage = msg.get("usage") if isinstance(msg, dict) else None
            if isinstance(msg_usage, dict):
                t_prompt = (
                    int(msg_usage.get("input_tokens") or 0)
                    + int(msg_usage.get("cache_read_input_tokens") or 0)
                    + int(msg_usage.get("cache_creation_input_tokens") or 0)
                )
                if t_prompt > 0:
                    last_turn_prompt = t_prompt
    occupancy = last_turn_prompt if last_turn_prompt > 0 else prompt_total
    fill_pct = (
        min(100.0, round(100.0 * occupancy / context_window, 1))
        if context_window and context_window > 0
        else None
    )

    compaction_count = 0
    if envelope.get("compacted") or envelope.get("compact_count"):
        compaction_count = int(envelope.get("compact_count") or 1)
    iterations = usage_dict.get("iterations")
    if isinstance(iterations, list):
        for item in iterations:
            if isinstance(item, dict) and "compact" in str(item.get("type", "")).lower():
                compaction_count += 1
    for line in stdout.splitlines():
        if "compact_boundary" in line.lower():
            compaction_count += 1
    if "compaction" in str(envelope.get("terminal_reason", "")).lower() and compaction_count == 0:
        compaction_count = 1

    return UsageMetrics(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read,
        cache_creation_tokens=cache_create,
        thinking_tokens=thinking,
        total_tokens=total_tokens,
        context_window=context_window,
        context_fill_pct=fill_pct,
        num_turns=int(envelope.get("num_turns") or 1),
        compacted=compaction_count > 0,
        compaction_count=compaction_count,
        cost_usd=cost_usd,
    )


def _extract_claude_stream_events(
    line: str,
    codename: str,
) -> tuple[list[ProgressEvent], dict[str, Any] | None]:
    stripped = line.strip()
    if not stripped.startswith("{"):
        return [], None
    try:
        obj = json.loads(stripped)
    except json.JSONDecodeError:
        return [], None
    if not isinstance(obj, dict):
        return [], None

    ev_type = obj.get("type")
    subtype = str(obj.get("subtype") or "").lower()
    events: list[ProgressEvent] = []
    result_env: dict[str, Any] | None = None

    if ev_type == "system":
        if "compact" in subtype:
            events.append(
                ProgressEvent(
                    codename=codename,
                    kind="compaction",
                    summary="Context sıkıştırıldı",
                )
            )
        elif subtype == "init":
            events.append(
                ProgressEvent(
                    codename=codename,
                    kind="status",
                    summary="Oturum başlatıldı",
                )
            )
    elif ev_type == "assistant":
        message = obj.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "tool_use":
                    name = str(block.get("name") or "tool")
                    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
                    target = (
                        inp.get("file_path")
                        or inp.get("path")
                        or inp.get("pattern")
                        or inp.get("query")
                        or ""
                    )
                    summary = f"{name}: {str(target)[:80]}" if target else f"Araç: {name}"
                    events.append(
                        ProgressEvent(
                            codename=codename,
                            kind="tool_call",
                            summary=summary,
                        )
                    )
                elif btype == "thinking":
                    text = str(block.get("thinking") or "").strip().replace("\n", " ")
                    preview = text[:90] + ("…" if len(text) > 90 else "")
                    events.append(
                        ProgressEvent(
                            codename=codename,
                            kind="thinking",
                            summary=preview or "Akıl yürütüyor...",
                        )
                    )
                elif btype == "text":
                    text = str(block.get("text") or "").strip()
                    if text:
                        events.append(
                            ProgressEvent(
                                codename=codename,
                                kind="message",
                                summary="Yanıt oluşturuluyor...",
                            )
                        )
    elif ev_type == "stream_event":
        inner = obj.get("event")
        if isinstance(inner, dict) and inner.get("type") == "content_block_start":
            cb = inner.get("content_block")
            if isinstance(cb, dict):
                cb_type = cb.get("type")
                if cb_type == "thinking":
                    events.append(
                        ProgressEvent(
                            codename=codename,
                            kind="thinking",
                            summary="Akıl yürütüyor...",
                        )
                    )
                elif cb_type == "text":
                    events.append(
                        ProgressEvent(
                            codename=codename,
                            kind="message",
                            summary="Yapılandırılmış yanıt yazılıyor...",
                        )
                    )
    elif ev_type == "result":
        result_env = obj
        events.append(
            ProgressEvent(
                codename=codename,
                kind="usage",
                summary="Yapılandırılmış çıktı hazır",
            )
        )

    return events, result_env


class ClaudeCliProvider(ModelProvider):
    provider_kind = "claude"

    def __init__(self, binary_path: str | None = None) -> None:
        self._binary_override = binary_path

    def _binary(self) -> str | None:
        return self._binary_override if self._binary_override is not None else find_claude_bin()

    def build_command(self, binary: str, request: RunRequest) -> list[str]:
        schema_str = json.dumps(export_strict_json_schema(request.output_schema))
        args = [
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
            "--include-partial-messages",
            "--json-schema",
            schema_str,
            "--safe-mode",
            "--permission-mode",
            "plan",
            "--permission-prompts",
            "none",
            "--no-session-persistence",
            "--tools",
            "Read,Glob,Grep",
            "--disallowedTools",
            "Edit,Write,Bash,PowerShell,NotebookEdit",
            "--system-prompt",
            request.system_prompt,
        ]
        if request.persona.model:
            args.extend(["--model", request.persona.model])
        if request.persona.effort:
            args.extend(["--effort", request.persona.effort])
        for extra in request.allowed_extra_dirs:
            args.extend(["--add-dir", str(extra.resolve())])
        return build_windows_cmd(binary, args)

    async def check_auth(self, persona: AgentPersona | None = None) -> AuthStatus:
        binary = self._binary()
        if not binary:
            return AuthStatus(
                provider="claude",
                binary_path=None,
                authenticated=False,
                detail="claude binary not found",
            )
        cmd = build_windows_cmd(binary, ["auth", "status"])
        try:
            rc, stdout, stderr = await run_subprocess(
                cmd,
                timeout_seconds=15,
                strip_env_vars=("ANTHROPIC_API_KEY",),
            )
        except Exception as exc:
            return AuthStatus(
                provider="claude",
                binary_path=binary,
                authenticated=False,
                detail=f"auth check failed: {exc}",
            )

        combined = f"{stdout}\n{stderr}".strip()
        lower = combined.lower()
        authenticated = rc == 0 and (
            '"loggedin": true' in lower
            or '"loggedin":true' in lower
            or "logged in" in lower
            or "authenticated" in lower
        )
        if rc == 0 and not authenticated and "not logged in" not in lower and "false" not in lower:
            authenticated = True
        return AuthStatus(
            provider="claude",
            binary_path=binary,
            authenticated=authenticated,
            detail=combined[:300] or f"exit code {rc}",
        )

    async def run(self, request: RunRequest) -> RunResult:
        started = time.monotonic()
        binary = self._binary()
        if not binary:
            return RunResult(
                codename=request.persona.codename,
                provider="claude",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - started,
                error="claude binary not found",
            )

        last_result_env: dict[str, Any] | None = None

        async def _on_line(line: str) -> None:
            nonlocal last_result_env
            events, env = _extract_claude_stream_events(line, request.persona.codename)
            if env is not None:
                last_result_env = env
            for ev in events:
                await emit_progress(request.on_progress, ev)

        cmd = self.build_command(binary, request)
        try:
            rc, stdout, stderr = await run_subprocess_streaming(
                cmd,
                cwd=request.target_dir,
                stdin_text=request.user_prompt,
                timeout_seconds=request.timeout_seconds,
                idle_timeout_seconds=request.idle_timeout_seconds,
                strip_env_vars=("ANTHROPIC_API_KEY",),
                on_stdout_line=_on_line,
            )
        except Exception as exc:
            return RunResult(
                codename=request.persona.codename,
                provider="claude",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - started,
                error=str(exc),
            )

        usage = _parse_claude_usage(stdout)
        quota = _parse_claude_quota(stdout)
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
                                candidate = obj.get("error") or obj.get("result") or obj.get("message")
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
                provider="claude",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=stdout,
                raw_stderr=stderr,
                duration_seconds=duration,
                error=f"claude exited with code {rc}: {err_detail[:400]}",
                usage=usage,
                quota=quota,
            )

        candidate = (
            json.dumps(last_result_env)
            if last_result_env is not None
            else (
                json.dumps(_find_claude_result_envelope(stdout))
                if _find_claude_result_envelope(stdout) is not None
                else stdout
            )
        )
        try:
            parsed = extract_json_payload(candidate, request.output_schema)
        except ValueError as exc:
            return RunResult(
                codename=request.persona.codename,
                provider="claude",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=stdout,
                raw_stderr=stderr,
                duration_seconds=duration,
                error=str(exc),
                usage=usage,
                quota=quota,
            )

        return RunResult(
            codename=request.persona.codename,
            provider="claude",
            model=request.persona.model,
            success=True,
            parsed_output=parsed,
            raw_stdout=stdout,
            raw_stderr=stderr,
            duration_seconds=duration,
            usage=usage,
            quota=quota,
        )
