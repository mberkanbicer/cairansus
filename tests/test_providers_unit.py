"""Unit tests for CLI provider command construction, streaming progress, envelopes, and usage."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from consensus.config import AgentPersona
from consensus.providers.agy import (
    AgyCliProvider,
    _extract_agy_stream_events,
    _parse_agy_usage,
)
from consensus.providers.base import (
    RunRequest,
    build_windows_cmd,
    extract_json_payload,
    run_subprocess_streaming,
)
from consensus.providers.claude import (
    ClaudeCliProvider,
    _extract_claude_stream_events,
    _parse_claude_usage,
)
from consensus.providers.codex import (
    CodexCliProvider,
    _extract_codex_stream_events,
    _parse_codex_usage,
)
from consensus.schemas import Round1Output

SAMPLE_ROUND1 = {
    "summary": "Review complete.",
    "findings": [
        {
            "id": "NOVA-01",
            "title": "Division by zero",
            "severity": "high",
            "category": "bug",
            "description": "Empty list causes ZeroDivisionError.",
            "evidence": [
                {
                    "file_path": "utils.py",
                    "line_range": "18-20",
                    "snippet_or_symbol": "average_scores",
                }
            ],
            "impact": "Crashes when scores list is empty.",
        }
    ],
    "open_questions": [],
}


def test_build_windows_cmd_wrapping() -> None:
    assert build_windows_cmd(r"C:\bin\claude.exe", ["-p"]) == [r"C:\bin\claude.exe", "-p"]
    assert build_windows_cmd(r"C:\npm\codex.cmd", ["exec"]) == [
        "cmd.exe",
        "/c",
        r"C:\npm\codex.cmd",
        "exec",
    ]
    assert build_windows_cmd(r"C:\npm\codex.ps1", ["exec"]) == [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        r"C:\npm\codex.ps1",
        "exec",
    ]


def test_extract_json_payload_handles_direct_envelope_and_fence() -> None:
    raw_direct = json.dumps(SAMPLE_ROUND1)
    assert extract_json_payload(raw_direct, Round1Output)["summary"] == "Review complete."

    raw_struct = json.dumps({"type": "result", "structured_output": SAMPLE_ROUND1})
    assert extract_json_payload(raw_struct, Round1Output)["findings"][0]["id"] == "NOVA-01"

    raw_fenced_env = json.dumps(
        {"result": f"Here is the output:\n```json\n{raw_direct}\n```"}
    )
    assert extract_json_payload(raw_fenced_env, Round1Output)["summary"] == "Review complete."


def _make_request(codename: str, provider: str, target_dir: Path) -> RunRequest:
    return RunRequest(
        persona=AgentPersona(codename=codename, provider=provider),  # type: ignore[arg-type]
        target_dir=target_dir,
        system_prompt=f"You are {codename}.",
        user_prompt="Inspect repo.",
        output_schema=Round1Output,
        timeout_seconds=30,
    )


def test_provider_commands_enforce_read_only(tmp_path: Path) -> None:
    claude = ClaudeCliProvider(binary_path=r"C:\bin\claude.exe")
    claude_cmd = claude.build_command(r"C:\bin\claude.exe", _make_request("Atlas", "claude", tmp_path))
    assert "--output-format" in claude_cmd
    assert "stream-json" in claude_cmd
    assert "--verbose" in claude_cmd
    assert "--include-partial-messages" in claude_cmd
    assert "--permission-mode" in claude_cmd
    assert "plan" in claude_cmd
    assert "--safe-mode" in claude_cmd
    assert "--tools" in claude_cmd
    assert "Read,Glob,Grep" in claude_cmd
    assert "--disallowedTools" in claude_cmd
    assert "Edit,Write,Bash,PowerShell,NotebookEdit" in claude_cmd
    assert "--json-schema" in claude_cmd

    codex = CodexCliProvider(binary_path=r"C:\npm\codex.cmd")
    codex_cmd = codex.build_command(
        r"C:\npm\codex.cmd",
        _make_request("Nova", "codex", tmp_path),
        tmp_path / "schema.json",
        tmp_path / "out.json",
    )
    assert codex_cmd[:3] == ["cmd.exe", "/c", r"C:\npm\codex.cmd"]
    assert "--sandbox" in codex_cmd
    assert "read-only" in codex_cmd
    assert 'approval_policy="never"' in codex_cmd
    assert "project_doc_max_bytes=0" in codex_cmd
    assert "--ignore-user-config" in codex_cmd
    assert "--ignore-rules" in codex_cmd
    assert "--json" in codex_cmd
    assert any(arg.startswith("mcp_servers.consensus_ro.command=") for arg in codex_cmd)
    assert any(arg.startswith("mcp_servers.consensus_ro.args=") for arg in codex_cmd)
    assert "mcp_servers.consensus_ro.enabled=true" in codex_cmd
    assert "--output-schema" in codex_cmd
    assert codex_cmd[-1] == "-"

    agy = AgyCliProvider(binary_path=r"C:\bin\agy.exe")
    agy_cmd = agy.build_command(
        r"C:\bin\agy.exe",
        _make_request("Orion", "agy", tmp_path),
        tmp_path / "schema.json",
    )
    assert "--input-format" in agy_cmd
    assert "--output-format" in agy_cmd
    assert agy_cmd.count("stream-json") == 2
    assert "-p" not in agy_cmd
    assert "--mode" in agy_cmd
    assert "plan" in agy_cmd
    assert "--sandbox" in agy_cmd
    assert "--disable-slash-commands" not in agy_cmd
    assert "--json-schema" in agy_cmd


async def test_run_subprocess_streaming_emits_lines() -> None:
    seen: list[str] = []

    async def on_line(line: str) -> None:
        seen.append(line)

    rc, stdout, stderr = await run_subprocess_streaming(
        [sys.executable, "-c", "print('line1'); print('line2')"],
        on_stdout_line=on_line,
    )
    assert rc == 0
    assert stderr == ""
    assert seen == ["line1", "line2"]
    assert "line1" in stdout and "line2" in stdout


async def test_run_subprocess_streaming_delivers_stdin_and_cancels() -> None:
    import asyncio

    rc, stdout, _ = await run_subprocess_streaming(
        [sys.executable, "-c", "import sys; data = sys.stdin.read(); print('ECHO:' + data)"],
        stdin_text="hello world",
    )
    assert rc == 0
    assert "ECHO:hello world" in stdout

    task = asyncio.create_task(
        run_subprocess_streaming(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            timeout_seconds=60,
        )
    )
    await asyncio.sleep(0.15)
    task.cancel()
    try:
        await task
        raise AssertionError("Expected CancelledError")
    except asyncio.CancelledError:
        pass


async def test_claude_run_mocked_envelope(tmp_path: Path) -> None:
    provider = ClaudeCliProvider(binary_path=r"C:\bin\claude.exe")
    envelope = json.dumps({"type": "result", "structured_output": SAMPLE_ROUND1})

    with patch(
        "consensus.providers.claude.run_subprocess_streaming",
        new=AsyncMock(return_value=(0, envelope, "")),
    ):
        result = await provider.run(_make_request("Atlas", "claude", tmp_path))

    assert result.success is True
    assert result.codename == "Atlas"
    assert result.parsed_output is not None
    assert result.parsed_output["summary"] == "Review complete."


async def test_codex_run_mocked_output_file(tmp_path: Path) -> None:
    provider = CodexCliProvider(binary_path=r"C:\npm\codex.cmd")

    async def fake_subprocess(
        cmd,
        *,
        cwd=None,
        stdin_text=None,
        timeout_seconds=180,
        idle_timeout_seconds=None,
        strip_env_vars=(),
        on_stdout_line=None,
        on_stderr_line=None,
    ):
        out_idx = cmd.index("-o") + 1
        Path(cmd[out_idx]).write_text(json.dumps(SAMPLE_ROUND1), encoding="utf-8")
        return 0, "", ""

    with patch("consensus.providers.codex.run_subprocess_streaming", side_effect=fake_subprocess):
        result = await provider.run(_make_request("Nova", "codex", tmp_path))

    assert result.success is True
    assert result.codename == "Nova"
    assert result.parsed_output is not None
    assert result.parsed_output["findings"][0]["id"] == "NOVA-01"


async def test_agy_run_mocked_response(tmp_path: Path) -> None:
    provider = AgyCliProvider(binary_path=r"C:\bin\agy.exe")
    envelope = json.dumps({"status": "SUCCESS", "response": json.dumps(SAMPLE_ROUND1)})

    with patch(
        "consensus.providers.agy.run_subprocess_streaming",
        new=AsyncMock(return_value=(0, envelope, "")),
    ):
        result = await provider.run(_make_request("Orion", "agy", tmp_path))

    assert result.success is True
    assert result.codename == "Orion"
    assert result.parsed_output is not None
    assert result.parsed_output["summary"] == "Review complete."


def test_stream_event_extractors_and_ndjson_usage() -> None:
    # Claude stream-json events + compaction + result usage
    claude_lines = [
        json.dumps({"type": "system", "subtype": "init"}),
        json.dumps(
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {"type": "thinking", "thinking": "Inspecting app.py for SQL injection"},
                        {"type": "tool_use", "name": "Read", "input": {"file_path": "app.py"}},
                    ]
                },
            }
        ),
        json.dumps({"type": "system", "subtype": "compact_boundary"}),
        json.dumps(
            {
                "type": "result",
                "num_turns": 2,
                "total_cost_usd": 0.42,
                "usage": {
                    "input_tokens": 1000,
                    "output_tokens": 500,
                    "cache_read_input_tokens": 9000,
                    "cache_creation_input_tokens": 0,
                    "output_tokens_details": {"thinking_tokens": 250},
                },
                "modelUsage": {
                    "claude-opus-5-6": {
                        "contextWindow": 1_000_000,
                        "thinkingTokens": 250,
                        "costUSD": 0.42,
                    }
                },
            }
        ),
    ]
    c_kinds = []
    for line in claude_lines:
        evs, _ = _extract_claude_stream_events(line, "Atlas")
        c_kinds.extend(ev.kind for ev in evs)
    assert "status" in c_kinds
    assert "thinking" in c_kinds
    assert "tool_call" in c_kinds
    assert "compaction" in c_kinds
    assert "usage" in c_kinds

    cu = _parse_claude_usage("\n".join(claude_lines))
    assert cu is not None
    assert cu.total_tokens == 10500
    assert cu.compacted is True
    assert cu.compaction_count >= 1
    assert cu.context_fill_pct == 1.0

    # Codex JSONL events + compaction + turn.completed usage
    codex_lines = [
        json.dumps({"type": "turn.started"}),
        json.dumps(
            {
                "type": "item.started",
                "item": {"type": "mcp_tool_call", "tool": "read_file", "arguments": {"path": "app.py"}},
            }
        ),
        json.dumps(
            {
                "type": "item.completed",
                "item": {"type": "reasoning", "text": "Checking query parameters"},
            }
        ),
        json.dumps({"type": "context_compacted"}),
        json.dumps(
            {
                "type": "turn.completed",
                "usage": {
                    "input_tokens": 40_000,
                    "cached_input_tokens": 12_000,
                    "output_tokens": 2_000,
                    "reasoning_output_tokens": 800,
                },
            }
        ),
    ]
    x_kinds = []
    for line in codex_lines:
        x_kinds.extend(ev.kind for ev in _extract_codex_stream_events(line, "Nova"))
    assert x_kinds == ["status", "tool_call", "thinking", "compaction", "usage"]

    xu = _parse_codex_usage("\n".join(codex_lines))
    assert xu is not None
    assert xu.total_tokens == 42_000
    assert xu.compacted is True
    assert xu.context_fill_pct == 10.0

    # agy stream-json events + final result usage
    agy_lines = [
        json.dumps({"type": "tool_call", "name": "read_file", "args": {"Path": "app.py"}}),
        json.dumps({"type": "thinking", "text": "Analyzing utils.py"}),
        json.dumps(
            {
                "status": "SUCCESS",
                "num_turns": 1,
                "usage": {
                    "input_tokens": 50_000,
                    "output_tokens": 3_000,
                    "thinking_tokens": 1_500,
                    "cache_read_tokens": 20_000,
                    "total_tokens": 53_000,
                },
            }
        ),
    ]
    a_kinds = []
    for line in agy_lines:
        a_kinds.extend(ev.kind for ev in _extract_agy_stream_events(line, "Orion"))
    assert a_kinds == ["tool_call", "thinking", "usage"]

    au = _parse_agy_usage("\n".join(agy_lines))
    assert au is not None
    assert au.total_tokens == 53_000
    assert au.thinking_tokens == 1_500
    assert au.context_fill_pct == 5.0

    # Real agy stream-json wrapped envelope: {"event": "result", "result": {...}}
    from consensus.providers.agy import _find_agy_result_envelope

    wrapped_agy = json.dumps(
        {
            "event": "result",
            "result": {
                "conversation_id": "abc",
                "status": "SUCCESS",
                "response": json.dumps(SAMPLE_ROUND1),
                "usage": {
                    "input_tokens": 20_000,
                    "output_tokens": 1_000,
                    "total_tokens": 21_000,
                },
            },
        }
    )
    unwrapped = _find_agy_result_envelope(wrapped_agy)
    assert unwrapped is not None
    assert extract_json_payload(json.dumps(unwrapped), Round1Output)["summary"] == "Review complete."
    wu = _parse_agy_usage(wrapped_agy)
    assert wu is not None
    assert wu.total_tokens == 21_000
    assert wu.context_fill_pct == 2.0

    # Real agy step_update NDJSON lines (no duplicates on DONE tool or text_delta)
    agy_step_lines = [
        json.dumps({"event": "init", "init": {"model": "gemini-4-neon-medium"}}),
        json.dumps(
            {
                "event": "step_update",
                "step_update": {"step_index": 0, "state": "DONE", "step_type": "user_input"},
            }
        ),
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "step_index": 1,
                    "state": "DONE",
                    "step_type": "agent_response",
                    "duration_seconds": 4.4,
                    "usage": {"input_tokens": 30_874, "output_tokens": 208, "thinking_tokens": 120},
                },
            }
        ),
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "step_index": 2,
                    "state": "ACTIVE",
                    "step_type": "tool",
                    "tool_name": "read_file",
                    "tool_info": {
                        "name": "read_file",
                        "parameters": {"Path": r"C:\repo\sample_repo\app.py"},
                    },
                },
            }
        ),
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "step_index": 2,
                    "state": "DONE",
                    "step_type": "tool",
                    "tool_name": "read_file",
                },
            }
        ),
        json.dumps(
            {
                "event": "step_update",
                "step_update": {
                    "step_index": 3,
                    "state": "ACTIVE",
                    "step_type": "agent_response",
                    "text_delta": "partial token",
                },
            }
        ),
    ]
    collected = []
    for line in agy_step_lines:
        collected.extend(_extract_agy_stream_events(line, "Orion"))
    assert [(ev.kind, ev.summary) for ev in collected] == [
        ("status", "Oturum başlatıldı"),
        ("thinking", "Adım #1 tamamlandı (4.4s) · 🧠 120 · 30.9k tok"),
        ("tool_call", "read_file: sample_repo/app.py"),
    ]

    # Claude stream_event partial messages: delta spam suppressed, start events emitted cleanly
    claude_partials = [
        json.dumps(
            {
                "type": "stream_event",
                "event": {"type": "content_block_start", "content_block": {"type": "thinking"}},
            }
        ),
        json.dumps(
            {
                "type": "stream_event",
                "event": {
                    "type": "content_block_delta",
                    "delta": {"type": "thinking_delta", "thinking": "tok1"},
                },
            }
        ),
        json.dumps(
            {
                "type": "stream_event",
                "event": {"type": "content_block_start", "content_block": {"type": "text"}},
            }
        ),
        json.dumps(
            {
                "type": "stream_event",
                "event": {
                    "type": "content_block_delta",
                    "delta": {"type": "text_delta", "text": "{"},
                },
            }
        ),
    ]
    c_events = []
    for line in claude_partials:
        evs, env = _extract_claude_stream_events(line, "Atlas")
        assert env is None
        c_events.extend(evs)
    assert [(ev.kind, ev.summary) for ev in c_events] == [
        ("thinking", "Akıl yürütüyor..."),
        ("message", "Yapılandırılmış yanıt yazılıyor..."),
    ]


def test_parse_all_provider_quotas() -> None:
    from consensus.providers.agy import _parse_agy_quota
    from consensus.providers.claude import _parse_claude_quota
    from consensus.providers.codex import _parse_codex_quota

    agy_text = (
        "Gemini Models\tWeekly Limit Remaining\t88%\t2027-01-03T18:30:27Z\n"
        "Gemini Models\tFive Hour Limit Remaining\t78%\t2026-12-30T00:08:47Z\n"
        "Claude and GPT models\tWeekly Limit Remaining\t100%\t\n"
    )
    aq = _parse_agy_quota(agy_text)
    assert aq is not None
    assert aq.five_hour_remaining_pct == 78.0
    assert aq.weekly_remaining_pct == 88.0
    assert aq.five_hour_resets_at == "2026-12-30T00:08:47Z"

    codex_obj = {
        "id": 2,
        "result": {
            "rateLimits": {
                "primary": {"usedPercent": 33, "windowDurationMins": 300, "resetsAt": 1798591036},
                "secondary": {"usedPercent": 5, "windowDurationMins": 10080, "resetsAt": 1799177836},
            }
        },
    }
    xq = _parse_codex_quota(codex_obj)
    assert xq is not None
    assert xq.five_hour_remaining_pct == 67.0
    assert xq.weekly_remaining_pct == 95.0

    claude_ndjson = json.dumps(
        {
            "type": "rate_limit_event",
            "rate_limit_info": {
                "unifiedWindows": {
                    "five_hour": {"utilization": 0.22, "resetsAt": 1798591200},
                    "seven_day": {"utilization": 0.49, "resetsAt": 1798718400},
                }
            },
        }
    )
    cq = _parse_claude_quota(claude_ndjson)
    assert cq is not None
    assert cq.five_hour_remaining_pct == 78.0
    assert cq.weekly_remaining_pct == 51.0
