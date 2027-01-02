"""Direct HTTP API-key model provider with strictly read-only repo inspection tools."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal
from urllib.parse import urlparse

import httpx

from consensus.config import AgentPersona, ProviderKind
from consensus.mcp_readonly import TOOLS as RO_TOOLS, ReadOnlyRepoServer
from consensus.providers.base import (
    AuthStatus,
    ModelProvider,
    ProgressEvent,
    RunRequest,
    RunResult,
    UsageMetrics,
    emit_progress,
    extract_json_payload,
)
from consensus.schemas import export_strict_json_schema

ApiKind = Literal["openai_api", "anthropic_api", "gemini_api"]
SecretResolver = Callable[[str], Awaitable[str | None]]

DEFAULT_BASE_URLS: dict[ApiKind, str] = {
    "openai_api": "https://api.openai.com/v1",
    "anthropic_api": "https://api.anthropic.com/v1",
    "gemini_api": "https://generativelanguage.googleapis.com/v1beta",
}

DEFAULT_ENV_VARS: dict[ApiKind, str] = {
    "openai_api": "OPENAI_API_KEY",
    "anthropic_api": "ANTHROPIC_API_KEY",
    "gemini_api": "GEMINI_API_KEY",
}

DEFAULT_CONTEXT_WINDOWS: dict[ApiKind, int] = {
    "openai_api": 200_000,
    "anthropic_api": 200_000,
    "gemini_api": 1_000_000,
}

MAX_TOOL_ROUNDS = 10


def _is_local_base_url(base_url: str | None) -> bool:
    if not base_url:
        return False
    try:
        parsed = urlparse(base_url.strip())
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False
    return host in {"localhost", "127.0.0.1", "::1"}


def _supports_reasoning_effort(model: str | None) -> bool:
    if not model:
        return False
    m = model.strip().lower()
    return (
        m.startswith(("o1", "o3", "o4", "gpt-5", "gpt-6"))
        or "reasoner" in m
        or "thinking" in m
        or "deepseek-r1" in m
    )


def _remaining_timeout(deadline: float, idle_seconds: float, provider_label: str) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError(f"API request exceeded max timeout for {provider_label}")
    return min(float(idle_seconds), remaining)


def _finalize_api_context_fill(usage: UsageMetrics, last_turn_input: int, api_kind: ApiKind) -> None:
    window = DEFAULT_CONTEXT_WINDOWS[api_kind]
    usage.context_window = window
    occupancy = last_turn_input if last_turn_input > 0 else usage.input_tokens
    if window > 0 and occupancy > 0:
        usage.context_fill_pct = min(100.0, round(100.0 * occupancy / window, 1))


def _execute_ro_tool(server: ReadOnlyRepoServer, name: str, args: dict[str, Any]) -> str:
    try:
        if name == "list_files":
            return server.list_files(
                subdir=str(args.get("subdir", ".")),
                max_files=int(args.get("max_files", 200)),
            )
        if name == "read_file":
            return server.read_file(
                path=str(args["path"]),
                start_line=int(args.get("start_line", 1)),
                end_line=int(args.get("end_line", 400)),
            )
        if name == "search_text":
            return server.search_text(
                query=str(args["query"]),
                max_matches=int(args.get("max_matches", 100)),
            )
        return f"ERROR: Unknown read-only tool: {name!r}"
    except Exception as exc:
        return f"ERROR: {exc}"


class ApiModelProvider(ModelProvider):
    """Calls OpenAI-compatible, Anthropic, or Gemini HTTP APIs with read-only repo tools."""

    def __init__(
        self,
        kind: ApiKind,
        secret_resolver: SecretResolver | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.provider_kind: ProviderKind = kind
        self._api_kind: ApiKind = kind
        self._secret_resolver = secret_resolver
        self._injected_client = http_client

    async def _resolve_api_key(self, persona: AgentPersona | None) -> str | None:
        if persona and persona.api_key_id and self._secret_resolver is not None:
            secret = await self._secret_resolver(persona.api_key_id)
            if secret:
                return secret.strip()
        if persona and persona.api_key_env:
            val = os.environ.get(persona.api_key_env)
            if val:
                return val.strip()
        default_env = DEFAULT_ENV_VARS[self._api_kind]
        val = os.environ.get(default_env)
        return val.strip() if val else None

    async def check_auth(self, persona: AgentPersona | None = None) -> AuthStatus:
        base_url = (persona.api_base_url if persona else None) or DEFAULT_BASE_URLS[self._api_kind]
        model = persona.model if persona else None
        key = await self._resolve_api_key(persona)
        if not model:
            return AuthStatus(
                provider=self.provider_kind,
                binary_path=base_url,
                authenticated=False,
                detail="API modeli adı belirtilmedi.",
            )
        if not key and not _is_local_base_url(base_url):
            env_hint = (persona.api_key_env if persona and persona.api_key_env else DEFAULT_ENV_VARS[self._api_kind])
            return AuthStatus(
                provider=self.provider_kind,
                binary_path=base_url,
                authenticated=False,
                detail=f"API anahtarı bulunamadı (kayıtlı anahtar seçin veya {env_hint} ayarlayın).",
            )
        src = "kayıtlı/env anahtar" if key else "yerel uç nokta"
        return AuthStatus(
            provider=self.provider_kind,
            binary_path=base_url,
            authenticated=True,
            detail=f"Hazır ({model} · {src})",
        )

    async def _run_openai(
        self,
        client: httpx.AsyncClient,
        request: RunRequest,
        api_key: str | None,
        base_url: str,
        ro_server: ReadOnlyRepoServer,
        system_with_schema: str,
        deadline: float,
    ) -> tuple[str, UsageMetrics]:
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["inputSchema"],
                },
            }
            for t in RO_TOOLS
        ]
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_with_schema},
            {"role": "user", "content": request.user_prompt},
        ]
        usage = UsageMetrics(num_turns=0)
        last_turn_input = 0
        send_reasoning = (
            request.persona.effort in ("low", "medium", "high")
            and _supports_reasoning_effort(request.persona.model)
        )

        for _ in range(MAX_TOOL_ROUNDS):
            read_timeout = _remaining_timeout(deadline, request.idle_timeout_seconds, "openai_api")
            body: dict[str, Any] = {
                "model": request.persona.model,
                "messages": messages,
                "tools": tools,
                "tool_choice": "auto",
            }
            if send_reasoning:
                body["reasoning_effort"] = request.persona.effort
            resp = await client.post(url, headers=headers, json=body, timeout=read_timeout)
            if resp.status_code == 400 and send_reasoning and "reasoning_effort" in resp.text.lower():
                send_reasoning = False
                body.pop("reasoning_effort", None)
                resp = await client.post(url, headers=headers, json=body, timeout=read_timeout)
            resp.raise_for_status()
            data = resp.json()

            u = data.get("usage") or {}
            turn_inp = int(u.get("prompt_tokens") or 0)
            turn_out = int(u.get("completion_tokens") or 0)
            usage.num_turns += 1
            usage.input_tokens += turn_inp
            usage.output_tokens += turn_out
            usage.total_tokens = usage.input_tokens + usage.output_tokens
            if turn_inp > 0:
                last_turn_input = turn_inp

            msg = ((data.get("choices") or [{}])[0]).get("message") or {}
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                content = msg.get("content") or ""
                if isinstance(content, list):
                    content = "".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
                _finalize_api_context_fill(usage, last_turn_input, "openai_api")
                return str(content), usage

            messages.append(msg)
            for tc in tool_calls:
                fn = tc.get("function") or {}
                name = str(fn.get("name") or "")
                raw_args = fn.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except json.JSONDecodeError:
                    args = {}
                await emit_progress(
                    request.on_progress,
                    ProgressEvent(
                        codename=request.persona.codename,
                        kind="tool_call",
                        summary=f"{name}({', '.join(f'{k}={v}' for k, v in args.items())})"[:140],
                    ),
                )
                result_text = await asyncio.to_thread(_execute_ro_tool, ro_server, name, args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", name),
                    "content": result_text,
                })

        raise RuntimeError(f"Exceeded max tool rounds ({MAX_TOOL_ROUNDS}) for openai_api")

    async def _run_anthropic(
        self,
        client: httpx.AsyncClient,
        request: RunRequest,
        api_key: str | None,
        base_url: str,
        ro_server: ReadOnlyRepoServer,
        system_with_schema: str,
        deadline: float,
    ) -> tuple[str, UsageMetrics]:
        url = f"{base_url.rstrip('/')}/messages"
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if api_key:
            headers["x-api-key"] = api_key

        tools = [
            {
                "name": t["name"],
                "description": t["description"],
                "input_schema": t["inputSchema"],
            }
            for t in RO_TOOLS
        ]
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": request.user_prompt},
        ]
        usage = UsageMetrics(num_turns=0)
        last_turn_input = 0

        for _ in range(MAX_TOOL_ROUNDS):
            read_timeout = _remaining_timeout(deadline, request.idle_timeout_seconds, "anthropic_api")
            body: dict[str, Any] = {
                "model": request.persona.model,
                "max_tokens": 8192,
                "system": system_with_schema,
                "messages": messages,
                "tools": tools,
            }
            resp = await client.post(url, headers=headers, json=body, timeout=read_timeout)
            resp.raise_for_status()
            data = resp.json()

            u = data.get("usage") or {}
            turn_inp = int(u.get("input_tokens") or 0)
            turn_out = int(u.get("output_tokens") or 0)
            turn_cache = int(u.get("cache_read_input_tokens") or 0)
            usage.num_turns += 1
            usage.input_tokens += turn_inp
            usage.output_tokens += turn_out
            usage.cache_read_tokens += turn_cache
            usage.total_tokens = usage.input_tokens + usage.cache_read_tokens + usage.output_tokens
            if turn_inp + turn_cache > 0:
                last_turn_input = turn_inp + turn_cache

            content = data.get("content") or []
            tool_uses = [block for block in content if isinstance(block, dict) and block.get("type") == "tool_use"]
            if not tool_uses:
                texts = [str(b.get("text", "")) for b in content if isinstance(b, dict) and b.get("type") == "text"]
                _finalize_api_context_fill(usage, last_turn_input, "anthropic_api")
                return "\n".join(texts), usage

            messages.append({"role": "assistant", "content": content})
            tool_results: list[dict[str, Any]] = []
            for tu in tool_uses:
                name = str(tu.get("name") or "")
                args = tu.get("input") or {}
                await emit_progress(
                    request.on_progress,
                    ProgressEvent(
                        codename=request.persona.codename,
                        kind="tool_call",
                        summary=f"{name}({', '.join(f'{k}={v}' for k, v in args.items())})"[:140],
                    ),
                )
                result_text = await asyncio.to_thread(_execute_ro_tool, ro_server, name, args)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.get("id", name),
                    "content": result_text,
                })
            messages.append({"role": "user", "content": tool_results})

        raise RuntimeError(f"Exceeded max tool rounds ({MAX_TOOL_ROUNDS}) for anthropic_api")

    async def _run_gemini(
        self,
        client: httpx.AsyncClient,
        request: RunRequest,
        api_key: str | None,
        base_url: str,
        ro_server: ReadOnlyRepoServer,
        system_with_schema: str,
        deadline: float,
    ) -> tuple[str, UsageMetrics]:
        model = request.persona.model or ""
        url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            headers["x-goog-api-key"] = api_key

        function_declarations = [
            {
                "name": t["name"],
                "description": t["description"],
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        k: {
                            "type": str(v.get("type", "string")).upper(),
                            "description": v.get("description", ""),
                        }
                        for k, v in (t["inputSchema"].get("properties") or {}).items()
                    },
                    **(
                        {"required": t["inputSchema"]["required"]}
                        if t["inputSchema"].get("required")
                        else {}
                    ),
                },
            }
            for t in RO_TOOLS
        ]
        contents: list[dict[str, Any]] = [
            {"role": "user", "parts": [{"text": request.user_prompt}]},
        ]
        usage = UsageMetrics(num_turns=0)
        last_turn_input = 0

        for _ in range(MAX_TOOL_ROUNDS):
            read_timeout = _remaining_timeout(deadline, request.idle_timeout_seconds, "gemini_api")
            body: dict[str, Any] = {
                "systemInstruction": {"parts": [{"text": system_with_schema}]},
                "contents": contents,
                "tools": [{"functionDeclarations": function_declarations}],
            }
            resp = await client.post(url, headers=headers, json=body, timeout=read_timeout)
            resp.raise_for_status()
            data = resp.json()

            u = data.get("usageMetadata") or {}
            turn_inp = int(u.get("promptTokenCount") or 0)
            turn_out = int(u.get("candidatesTokenCount") or 0)
            turn_think = int(u.get("thoughtsTokenCount") or 0)
            turn_total = int(u.get("totalTokenCount") or (turn_inp + turn_out + turn_think))
            usage.num_turns += 1
            usage.input_tokens += turn_inp
            usage.output_tokens += turn_out
            usage.thinking_tokens += turn_think
            usage.total_tokens += turn_total
            if turn_inp > 0:
                last_turn_input = turn_inp

            cand = (data.get("candidates") or [{}])[0]
            content_obj = cand.get("content") or {"role": "model", "parts": []}
            parts = content_obj.get("parts") or []
            fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]
            if not fn_calls:
                texts = [str(p.get("text", "")) for p in parts if isinstance(p, dict) and "text" in p]
                _finalize_api_context_fill(usage, last_turn_input, "gemini_api")
                return "\n".join(texts), usage

            contents.append(content_obj)
            response_parts: list[dict[str, Any]] = []
            for fc in fn_calls:
                name = str(fc.get("name") or "")
                args = fc.get("args") or {}
                await emit_progress(
                    request.on_progress,
                    ProgressEvent(
                        codename=request.persona.codename,
                        kind="tool_call",
                        summary=f"{name}({', '.join(f'{k}={v}' for k, v in args.items())})"[:140],
                    ),
                )
                result_text = await asyncio.to_thread(_execute_ro_tool, ro_server, name, args)
                response_parts.append({
                    "functionResponse": {
                        "name": name,
                        "response": {"result": result_text},
                    }
                })
            contents.append({"role": "user", "parts": response_parts})

        raise RuntimeError(f"Exceeded max tool rounds ({MAX_TOOL_ROUNDS}) for gemini_api")

    async def run(self, request: RunRequest) -> RunResult:
        start = time.monotonic()
        persona = request.persona
        base_url = persona.api_base_url or DEFAULT_BASE_URLS[self._api_kind]
        if not persona.model:
            return RunResult(
                codename=persona.codename,
                provider=self.provider_kind,
                model=None,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - start,
                error="API model name is required.",
            )

        api_key = await self._resolve_api_key(persona)
        if not api_key and not _is_local_base_url(base_url):
            env_hint = persona.api_key_env or DEFAULT_ENV_VARS[self._api_kind]
            return RunResult(
                codename=persona.codename,
                provider=self.provider_kind,
                model=persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - start,
                error=f"Missing API key (select a saved key or set {env_hint}).",
            )

        schema_json = json.dumps(
            export_strict_json_schema(request.output_schema),
            ensure_ascii=False,
            indent=2,
        )
        system_with_schema = (
            f"{request.system_prompt}\n\n"
            "You have strictly read-only repository tools: list_files, read_file, search_text. "
            "Markdown files (*.md) are excluded automatically.\n"
            "When ready, return ONLY a single valid JSON object conforming strictly to this JSON Schema:\n"
            f"{schema_json}"
        )
        ro_server = ReadOnlyRepoServer(
            root=request.target_dir,
            exclude_markdown=True,
            extra_roots=request.allowed_extra_dirs,
        )

        await emit_progress(
            request.on_progress,
            ProgressEvent(
                codename=persona.codename,
                kind="status",
                summary=f"API modeli başlatılıyor: {persona.model}",
            ),
        )

        deadline = start + float(request.timeout_seconds)

        async def _execute_with_client(client: httpx.AsyncClient) -> tuple[str, UsageMetrics]:
            if self._api_kind == "openai_api":
                return await self._run_openai(
                    client, request, api_key, base_url, ro_server, system_with_schema, deadline
                )
            if self._api_kind == "anthropic_api":
                return await self._run_anthropic(
                    client, request, api_key, base_url, ro_server, system_with_schema, deadline
                )
            return await self._run_gemini(
                client, request, api_key, base_url, ro_server, system_with_schema, deadline
            )

        try:
            if self._injected_client is not None:
                raw_text, usage = await _execute_with_client(self._injected_client)
            else:
                timeout = httpx.Timeout(
                    connect=30.0,
                    read=float(request.idle_timeout_seconds),
                    write=30.0,
                    pool=30.0,
                )
                async with httpx.AsyncClient(timeout=timeout) as client:
                    raw_text, usage = await _execute_with_client(client)
        except Exception as exc:
            return RunResult(
                codename=persona.codename,
                provider=self.provider_kind,
                model=persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - start,
                error=str(exc),
            )

        try:
            parsed = extract_json_payload(raw_text, request.output_schema)
        except Exception as exc:
            return RunResult(
                codename=persona.codename,
                provider=self.provider_kind,
                model=persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=raw_text,
                raw_stderr="",
                duration_seconds=time.monotonic() - start,
                error=str(exc),
                usage=usage,
            )

        return RunResult(
            codename=persona.codename,
            provider=self.provider_kind,
            model=persona.model,
            success=True,
            parsed_output=parsed,
            raw_stdout=raw_text,
            raw_stderr="",
            duration_seconds=time.monotonic() - start,
            usage=usage,
        )
