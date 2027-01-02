"""Shared CLI provider interfaces, streaming subprocess helpers, and JSON extraction."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from consensus.config import AgentPersona, ProviderKind

ProgressKind = Literal[
    "status",
    "thinking",
    "tool_call",
    "tool_result",
    "message",
    "compaction",
    "usage",
]


class ProgressEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codename: str
    kind: ProgressKind
    summary: str
    detail: str | None = None


ProgressCallback = Callable[[ProgressEvent], Awaitable[None]]
LineCallback = Callable[[str], Awaitable[None]]


class AuthStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderKind
    binary_path: str | None
    authenticated: bool
    detail: str


class UsageMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    thinking_tokens: int = 0
    total_tokens: int = 0
    context_window: int | None = None
    context_fill_pct: float | None = None
    num_turns: int = 1
    compacted: bool = False
    compaction_count: int = 0
    cost_usd: float | None = None


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    persona: AgentPersona
    target_dir: Path
    allowed_extra_dirs: list[Path] = Field(default_factory=list)
    system_prompt: str
    user_prompt: str
    output_schema: type[BaseModel]
    timeout_seconds: int = 1800
    idle_timeout_seconds: int = 600
    on_progress: ProgressCallback | None = Field(default=None, exclude=True)


class QuotaSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: ProviderKind
    five_hour_remaining_pct: float | None = None
    five_hour_resets_at: str | None = None
    weekly_remaining_pct: float | None = None
    weekly_resets_at: str | None = None
    source: str = ""
    updated_at: str = ""


class RunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    codename: str
    provider: ProviderKind
    model: str | None
    success: bool
    parsed_output: dict[str, Any] | None
    raw_stdout: str
    raw_stderr: str
    duration_seconds: float
    error: str | None = None
    usage: UsageMetrics | None = None
    quota: QuotaSnapshot | None = None


class ModelProvider(ABC):
    """Abstract adapter for a subscription-backed local CLI agent."""

    provider_kind: ProviderKind

    @abstractmethod
    async def check_auth(self, persona: AgentPersona | None = None) -> AuthStatus:
        """Check whether the CLI binary is installed and signed in."""

    async def fetch_quota(self) -> QuotaSnapshot | None:
        """Fetch current subscription quota windows if supported without a full turn."""
        return None

    @abstractmethod
    async def run(self, request: RunRequest) -> RunResult:
        """Execute a single read-only structured turn."""


def build_windows_cmd(binary: str, args: list[str]) -> list[str]:
    """Wrap Windows .cmd/.bat/.ps1 shims safely for create_subprocess_exec."""
    lower = binary.lower()
    if lower.endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", binary, *args]
    if lower.endswith(".ps1"):
        return [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            binary,
            *args,
        ]
    return [binary, *args]


async def emit_progress(
    callback: ProgressCallback | None,
    event: ProgressEvent,
) -> None:
    """Invoke progress callback safely without failing the underlying CLI run."""
    if callback is None:
        return
    try:
        await callback(event)
    except Exception:
        pass


async def run_subprocess(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    stdin_text: str | None = None,
    timeout_seconds: float = 180,
    strip_env_vars: tuple[str, ...] = (),
) -> tuple[int, str, str]:
    """Run a subprocess asynchronously and return (returncode, stdout, stderr)."""
    env: dict[str, str] | None = None
    if strip_env_vars:
        env = dict(os.environ)
        for var in strip_env_vars:
            env.pop(var, None)

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        stdin=asyncio.subprocess.PIPE if stdin_text is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    input_bytes = stdin_text.encode("utf-8") if stdin_text is not None else None
    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(input=input_bytes),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        await proc.wait()
        raise TimeoutError(f"Subprocess timed out after {timeout_seconds}s: {cmd[0]}")

    return (
        proc.returncode if proc.returncode is not None else -1,
        stdout_bytes.decode("utf-8", errors="replace"),
        stderr_bytes.decode("utf-8", errors="replace"),
    )


async def run_subprocess_streaming(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    stdin_text: str | None = None,
    timeout_seconds: float = 1800,
    idle_timeout_seconds: float | None = None,
    strip_env_vars: tuple[str, ...] = (),
    on_stdout_line: LineCallback | None = None,
    on_stderr_line: LineCallback | None = None,
) -> tuple[int, str, str]:
    """Run a subprocess with activity-aware idle timeout and hard ceiling timeout."""
    env: dict[str, str] | None = None
    if strip_env_vars:
        env = dict(os.environ)
        for var in strip_env_vars:
            env.pop(var, None)

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
        stdin=asyncio.subprocess.PIPE if stdin_text is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        limit=16 * 1024 * 1024,
    )

    stdout_lines: list[str] = []
    stderr_lines: list[str] = []
    started = time.monotonic()
    last_activity = started
    done_event = asyncio.Event()
    timeout_reason: list[str] = []

    async def _feed_stdin() -> None:
        if stdin_text is None or proc.stdin is None:
            return
        try:
            proc.stdin.write(stdin_text.encode("utf-8"))
            await proc.stdin.drain()
            if proc.stdin.can_write_eof():
                proc.stdin.write_eof()
            proc.stdin.close()
            await proc.stdin.wait_closed()
        except Exception:
            pass

    async def _pump(
        stream: asyncio.StreamReader | None,
        buf: list[str],
        callback: LineCallback | None,
    ) -> None:
        nonlocal last_activity
        if stream is None:
            return
        while True:
            raw = await stream.readline()
            if not raw:
                break
            last_activity = time.monotonic()
            line = raw.decode("utf-8", errors="replace")
            buf.append(line)
            if callback is not None:
                try:
                    await callback(line.rstrip("\r\n"))
                except Exception:
                    pass

    async def _watchdog() -> None:
        while not done_event.is_set():
            try:
                await asyncio.wait_for(done_event.wait(), timeout=0.5)
                return
            except asyncio.TimeoutError:
                pass
            now = time.monotonic()
            if now - started > timeout_seconds:
                timeout_reason.append(
                    f"Subprocess exceeded max timeout ({timeout_seconds}s): {cmd[0]}"
                )
            elif idle_timeout_seconds is not None and (now - last_activity) > idle_timeout_seconds:
                timeout_reason.append(
                    f"Subprocess idle timeout after {idle_timeout_seconds}s of no output: {cmd[0]}"
                )
            if timeout_reason:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                return

    async def _wait_all() -> int:
        try:
            await asyncio.gather(
                _feed_stdin(),
                _pump(proc.stdout, stdout_lines, on_stdout_line),
                _pump(proc.stderr, stderr_lines, on_stderr_line),
            )
            return await proc.wait()
        finally:
            done_event.set()

    watchdog_task = asyncio.create_task(_watchdog())
    try:
        rc = await _wait_all()
        if timeout_reason:
            raise TimeoutError(timeout_reason[0])
    except asyncio.CancelledError:
        done_event.set()
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        try:
            await proc.wait()
        except Exception:
            pass
        raise
    finally:
        done_event.set()
        watchdog_task.cancel()
        try:
            await watchdog_task
        except (asyncio.CancelledError, Exception):
            pass

    return (rc, "".join(stdout_lines), "".join(stderr_lines))


_ENVELOPE_KEYS = ("structured_output", "result", "response", "output", "text", "data")
_FENCE_RE = re.compile(r"```(?:json)?\s*\n?(.*?)\n?```", re.DOTALL | re.IGNORECASE)


def _try_validate(candidate: Any, schema_cls: type[BaseModel]) -> dict[str, Any] | None:
    if isinstance(candidate, dict):
        try:
            validated = schema_cls.model_validate(candidate)
            return validated.model_dump(mode="json")
        except ValidationError:
            return None
    if isinstance(candidate, str):
        text = candidate.strip()
        if not text:
            return None
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return None
        return _try_validate(parsed, schema_cls)
    return None


def _extract_from_text(text: str, schema_cls: type[BaseModel]) -> dict[str, Any] | None:
    stripped = text.strip()
    if not stripped:
        return None

    # 1. Direct JSON parse (or CLI envelope object)
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        parsed = None

    if parsed is not None:
        direct = _try_validate(parsed, schema_cls)
        if direct is not None:
            return direct
        if isinstance(parsed, dict):
            for key in _ENVELOPE_KEYS:
                if key in parsed and parsed[key] is not None:
                    nested = _try_validate(parsed[key], schema_cls)
                    if nested is not None:
                        return nested
                    if isinstance(parsed[key], str):
                        from_nested_text = _extract_from_fences_and_braces(parsed[key], schema_cls)
                        if from_nested_text is not None:
                            return from_nested_text

    # 2. Markdown code fences or embedded JSON object
    return _extract_from_fences_and_braces(stripped, schema_cls)


def _extract_from_fences_and_braces(text: str, schema_cls: type[BaseModel]) -> dict[str, Any] | None:
    for match in _FENCE_RE.finditer(text):
        validated = _try_validate(match.group(1), schema_cls)
        if validated is not None:
            return validated

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        validated = _try_validate(text[start : end + 1], schema_cls)
        if validated is not None:
            return validated

    return None


def extract_json_payload(raw_text: str, schema_cls: type[BaseModel]) -> dict[str, Any]:
    """Extract and validate a JSON object matching schema_cls from raw CLI output."""
    result = _extract_from_text(raw_text, schema_cls)
    if result is not None:
        return result

    preview = raw_text.strip()[:400]
    raise ValueError(
        f"Could not extract valid {schema_cls.__name__} JSON from output. "
        f"Preview: {preview!r}"
    )
