"""OpenAI Codex CLI read-only structured adapter with live JSONL progress streaming."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from consensus.config import AgentPersona, find_codex_bin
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

_CODEX_DEFAULT_CONTEXT_WINDOW = 400_000


def _unix_to_iso(ts: Any) -> str | None:
    if isinstance(ts, (int, float)) and ts > 0:
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    return None


def _parse_codex_quota(payload: dict[str, Any]) -> QuotaSnapshot | None:
    result = payload.get("result")
    if not isinstance(result, dict):
        return None
    rl = result.get("rateLimits")
    if not isinstance(rl, dict):
        return None

    five_pct: float | None = None
    five_reset: str | None = None
    week_pct: float | None = None
    week_reset: str | None = None

    primary = rl.get("primary")
    if isinstance(primary, dict) and primary.get("usedPercent") is not None:
        five_pct = round(max(0.0, 100.0 - float(primary["usedPercent"])), 1)
        five_reset = _unix_to_iso(primary.get("resetsAt"))

    secondary = rl.get("secondary")
    if isinstance(secondary, dict) and secondary.get("usedPercent") is not None:
        week_pct = round(max(0.0, 100.0 - float(secondary["usedPercent"])), 1)
        week_reset = _unix_to_iso(secondary.get("resetsAt"))

    if five_pct is None and week_pct is None:
        return None
    return QuotaSnapshot(
        provider="codex",
        five_hour_remaining_pct=five_pct,
        five_hour_resets_at=five_reset,
        weekly_remaining_pct=week_pct,
        weekly_resets_at=week_reset,
        source="codex_app_server",
        updated_at=datetime.now(timezone.utc).isoformat(),
    )


def _build_codex_invocation(binary: str, args: list[str]) -> list[str]:
    """Invoke node + codex.js directly for npm shims so cmd.exe never mangles TOML -c args."""
    bin_path = Path(binary)
    if bin_path.suffix.lower() in {".cmd", ".ps1"}:
        codex_js = bin_path.parent / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
        node_exe = shutil.which("node")
        if codex_js.exists() and node_exe:
            return [node_exe, str(codex_js), *args]
    return build_windows_cmd(binary, args)


def _extract_codex_stream_events(line: str, codename: str) -> list[ProgressEvent]:
    stripped = line.strip()
    if not stripped.startswith("{"):
        return []
    try:
        event = json.loads(stripped)
    except json.JSONDecodeError:
        return []
    if not isinstance(event, dict):
        return []

    ev_type = str(event.get("type", "")).lower()
    events: list[ProgressEvent] = []

    if ev_type == "thread.started":
        events.append(ProgressEvent(codename=codename, kind="status", summary="Oturum başlatıldı"))
    elif ev_type == "turn.started":
        events.append(ProgressEvent(codename=codename, kind="status", summary="İnceleme adımı başladı"))
    elif "compact" in ev_type:
        events.append(ProgressEvent(codename=codename, kind="compaction", summary="Context sıkıştırıldı"))
    elif ev_type in {"item.started", "item.completed"}:
        item = event.get("item")
        if isinstance(item, dict):
            itype = str(item.get("type", "")).lower()
            if itype == "mcp_tool_call":
                tool = str(item.get("tool") or item.get("name") or "mcp_tool")
                args = item.get("arguments") if isinstance(item.get("arguments"), dict) else {}
                target = args.get("path") or args.get("query") or args.get("subdir") or ""
                if ev_type == "item.started":
                    summary = f"{tool}: {str(target)[:80]}" if target else f"MCP: {tool}"
                    events.append(ProgressEvent(codename=codename, kind="tool_call", summary=summary))
            elif itype == "reasoning":
                text = str(item.get("text") or "").strip().replace("\n", " ")
                if ev_type == "item.completed" and text:
                    preview = text[:90] + ("…" if len(text) > 90 else "")
                    events.append(ProgressEvent(codename=codename, kind="thinking", summary=preview))
            elif itype == "command_execution" and ev_type == "item.started":
                cmd_text = str(item.get("command") or "")[:70]
                events.append(
                    ProgressEvent(codename=codename, kind="tool_call", summary=f"Komut: {cmd_text}")
                )
            elif itype == "agent_message" and ev_type == "item.completed":
                events.append(
                    ProgressEvent(
                        codename=codename,
                        kind="message",
                        summary="Yapılandırılmış yanıt hazırlandı",
                    )
                )
    elif ev_type == "turn.completed":
        usage = event.get("usage")
        if isinstance(usage, dict):
            total = int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
            events.append(
                ProgressEvent(
                    codename=codename,
                    kind="usage",
                    summary=f"Tur tamamlandı ({total / 1000:.1f}k tok)",
                )
            )
    return events


_LIMIT_ERROR_MARKERS = (
    "usage limit",
    "rate limit",
    "quota",
    "too many requests",
    "limit exceeded",
    "429",
)


def _format_limit_prefix(message: str) -> str:
    low = message.lower()
    if any(m in low for m in _LIMIT_ERROR_MARKERS):
        return f"Limit doldu: {message}"
    return message


def _extract_codex_error(stdout: str, stderr: str) -> str:
    """Extract the most informative error from Codex JSONL stdout or stderr."""
    detail = ""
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
        ev_type = str(obj.get("type", "")).lower()
        if ev_type == "turn.failed" and isinstance(obj.get("error"), dict):
            msg = str(obj["error"].get("message") or "").strip()
            if msg:
                detail = msg
                break
        if ev_type == "error":
            msg = str(obj.get("message") or (obj.get("error", {}).get("message") if isinstance(obj.get("error"), dict) else "") or "").strip()
            if msg:
                detail = msg
                break
    if not detail:
        detail = stderr.strip()
    if not detail:
        for line in reversed(stdout.splitlines()):
            if line.strip():
                detail = line.strip()
                break
    return _format_limit_prefix(detail[:400])


def _parse_codex_usage(stdout: str) -> UsageMetrics | None:
    stripped = stdout.strip()
    if not stripped:
        return None

    found_any = False
    input_tokens = 0
    last_turn_input_tokens = 0
    cache_read = 0
    output_tokens = 0
    thinking = 0
    turns = 0
    compaction_count = 0
    context_window: int | None = None

    for line in stripped.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue

        ev_type = str(event.get("type", "")).lower()
        if "compact" in ev_type:
            found_any = True
            compaction_count += 1
        if event.get("context_window"):
            context_window = int(event["context_window"])

        usage = event.get("usage")
        if ev_type == "turn.completed" or isinstance(usage, dict):
            if ev_type == "turn.completed":
                turns += 1
            if isinstance(usage, dict):
                found_any = True
                turn_inp = int(usage.get("input_tokens") or 0)
                input_tokens += turn_inp
                if turn_inp > 0:
                    last_turn_input_tokens = turn_inp
                cache_read += int(usage.get("cached_input_tokens") or 0)
                output_tokens += int(usage.get("output_tokens") or 0)
                thinking += int(usage.get("reasoning_output_tokens") or 0)

    if not found_any:
        return None

    effective_window = context_window or _CODEX_DEFAULT_CONTEXT_WINDOW
    total_tokens = input_tokens + output_tokens
    occupancy = last_turn_input_tokens if turns > 1 and last_turn_input_tokens > 0 else input_tokens
    fill_pct = (
        min(100.0, round(100.0 * occupancy / effective_window, 1))
        if effective_window > 0
        else None
    )
    return UsageMetrics(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read,
        cache_creation_tokens=0,
        thinking_tokens=thinking,
        total_tokens=total_tokens,
        context_window=effective_window,
        context_fill_pct=fill_pct,
        num_turns=max(1, turns),
        compacted=compaction_count > 0,
        compaction_count=compaction_count,
        cost_usd=None,
    )


class CodexCliProvider(ModelProvider):
    provider_kind = "codex"

    def __init__(self, binary_path: str | None = None) -> None:
        self._binary_override = binary_path

    def _binary(self) -> str | None:
        return self._binary_override if self._binary_override is not None else find_codex_bin()

    def build_command(
        self,
        binary: str,
        request: RunRequest,
        schema_path: Path,
        output_path: Path,
    ) -> list[str]:
        python_posix = Path(sys.executable).resolve().as_posix()
        target_posix = request.target_dir.resolve().as_posix()
        mcp_args = ["-m", "consensus.mcp_readonly", "--root", target_posix]
        for extra in request.allowed_extra_dirs:
            mcp_args.extend(["--extra-root", extra.resolve().as_posix()])
        mcp_args_toml = json.dumps(mcp_args)
        args = [
            "exec",
            "--sandbox",
            "read-only",
            "--config",
            'approval_policy="never"',
            "-c",
            "project_doc_max_bytes=0",
            "--ignore-user-config",
            "--ignore-rules",
            "--no-read-memories",
            "--no-subagents",
            "--skip-git-repo-check",
            "--ephemeral",
            "--color",
            "never",
            "--json",
            "-c",
            f'mcp_servers.consensus_ro.command="{python_posix}"',
            "-c",
            f"mcp_servers.consensus_ro.args={mcp_args_toml}",
            "-c",
            "mcp_servers.consensus_ro.enabled=true",
            "-C",
            str(request.target_dir),
            "--output-schema",
            str(schema_path),
            "-o",
            str(output_path),
        ]
        if request.persona.model:
            args.extend(["-m", request.persona.model])
        if request.persona.effort:
            args.extend(["--effort", request.persona.effort])
        args.append("-")
        return _build_codex_invocation(binary, args)

    async def check_auth(self, persona: AgentPersona | None = None) -> AuthStatus:
        binary = self._binary()
        if not binary:
            return AuthStatus(
                provider="codex",
                binary_path=None,
                authenticated=False,
                detail="codex binary not found",
            )
        cmd = _build_codex_invocation(binary, ["login", "status"])
        try:
            rc, stdout, stderr = await run_subprocess(
                cmd,
                timeout_seconds=15,
                strip_env_vars=("OPENAI_API_KEY",),
            )
        except Exception as exc:
            return AuthStatus(
                provider="codex",
                binary_path=binary,
                authenticated=False,
                detail=f"auth check failed: {exc}",
            )

        combined = f"{stdout}\n{stderr}".strip()
        lower = combined.lower()
        authenticated = rc == 0 and "not logged in" not in lower
        return AuthStatus(
            provider="codex",
            binary_path=binary,
            authenticated=authenticated,
            detail=combined[:300] or f"exit code {rc}",
        )

    async def fetch_quota(self) -> QuotaSnapshot | None:
        binary = self._binary()
        if not binary:
            return None
        cmd = _build_codex_invocation(binary, ["app-server"])
        env = dict(os.environ)
        env.pop("OPENAI_API_KEY", None)
        proc: asyncio.subprocess.Process | None = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                env=env,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            assert proc.stdin is not None and proc.stdout is not None
            messages = [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"clientInfo": {"name": "consensus", "version": "0.2.0"}},
                },
                {"jsonrpc": "2.0", "method": "initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read", "params": {}},
            ]
            for msg in messages:
                proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
            await proc.stdin.drain()

            async def _read_response() -> QuotaSnapshot | None:
                assert proc is not None and proc.stdout is not None
                for _ in range(30):
                    raw = await proc.stdout.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line.startswith("{"):
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(obj, dict) and obj.get("id") == 2:
                        return _parse_codex_quota(obj)
                return None

            return await asyncio.wait_for(_read_response(), timeout=12.0)
        except Exception:
            return None
        finally:
            if proc is not None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                try:
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
                except Exception:
                    pass

    async def run(self, request: RunRequest) -> RunResult:
        started = time.monotonic()
        binary = self._binary()
        if not binary:
            return RunResult(
                codename=request.persona.codename,
                provider="codex",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - started,
                error="codex binary not found",
            )

        async def _on_line(line: str) -> None:
            for ev in _extract_codex_stream_events(line, request.persona.codename):
                await emit_progress(request.on_progress, ev)

        combined_prompt = f"{request.system_prompt}\n\n---\n\n{request.user_prompt}"
        schema_dict = export_strict_json_schema(request.output_schema)

        with tempfile.TemporaryDirectory(prefix="consensus_codex_") as tmpdir:
            schema_path = Path(tmpdir) / "schema.json"
            output_path = Path(tmpdir) / "last_message.json"
            schema_path.write_text(json.dumps(schema_dict), encoding="utf-8")

            cmd = self.build_command(binary, request, schema_path, output_path)
            try:
                rc, stdout, stderr = await run_subprocess_streaming(
                    cmd,
                    cwd=request.target_dir,
                    stdin_text=combined_prompt,
                    timeout_seconds=request.timeout_seconds,
                    idle_timeout_seconds=request.idle_timeout_seconds,
                    strip_env_vars=("OPENAI_API_KEY",),
                    on_stdout_line=_on_line,
                )
            except Exception as exc:
                return RunResult(
                    codename=request.persona.codename,
                    provider="codex",
                    model=request.persona.model,
                    success=False,
                    parsed_output=None,
                    raw_stdout="",
                    raw_stderr="",
                    duration_seconds=time.monotonic() - started,
                    error=str(exc),
                )

            duration = time.monotonic() - started
            file_output = (
                output_path.read_text(encoding="utf-8", errors="replace")
                if output_path.exists()
                else ""
            )

        usage = _parse_codex_usage(stdout)
        if rc != 0:
            err_detail = _extract_codex_error(stdout, stderr)
            return RunResult(
                codename=request.persona.codename,
                provider="codex",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=file_output or stdout,
                raw_stderr=stderr,
                duration_seconds=duration,
                error=f"codex exited with code {rc}: {err_detail}",
                usage=usage,
            )

        candidate_text = file_output.strip() or stdout
        try:
            parsed = extract_json_payload(candidate_text, request.output_schema)
        except ValueError as exc:
            return RunResult(
                codename=request.persona.codename,
                provider="codex",
                model=request.persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=candidate_text,
                raw_stderr=stderr,
                duration_seconds=duration,
                error=str(exc),
                usage=usage,
            )

        return RunResult(
            codename=request.persona.codename,
            provider="codex",
            model=request.persona.model,
            success=True,
            parsed_output=parsed,
            raw_stdout=candidate_text,
            raw_stderr=stderr,
            duration_seconds=duration,
            usage=usage,
        )
