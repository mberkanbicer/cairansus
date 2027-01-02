"""Generic adapter for user-supplied local CLI agents."""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from consensus.config import AgentPersona, ProviderKind
from consensus.providers.base import (
    AuthStatus,
    ModelProvider,
    ProgressEvent,
    RunRequest,
    RunResult,
    build_windows_cmd,
    emit_progress,
    extract_json_payload,
    run_subprocess_streaming,
)
from consensus.schemas import export_strict_json_schema


def _resolve_custom_bin(command: str | None) -> str | None:
    if not command or not command.strip():
        return None
    raw = command.strip()
    candidate = Path(raw)
    if candidate.is_file():
        return str(candidate.resolve())
    return shutil.which(raw)


class CustomCliProvider(ModelProvider):
    """Runs an arbitrary user-configured local CLI with placeholder expansion or stdin prompt."""

    provider_kind: ProviderKind = "custom_cli"

    async def check_auth(self, persona: AgentPersona | None = None) -> AuthStatus:
        command = persona.cli_command if persona else None
        if not command:
            return AuthStatus(
                provider=self.provider_kind,
                binary_path=None,
                authenticated=False,
                detail="Özel CLI komutu tanımlanmadı.",
            )
        binary = _resolve_custom_bin(command)
        if not binary:
            return AuthStatus(
                provider=self.provider_kind,
                binary_path=None,
                authenticated=False,
                detail=f"CLI ikili dosyası bulunamadı: {command}",
            )
        return AuthStatus(
            provider=self.provider_kind,
            binary_path=binary,
            authenticated=True,
            detail=f"Hazır: {binary}",
        )

    async def run(self, request: RunRequest) -> RunResult:
        start = time.monotonic()
        persona = request.persona
        binary = _resolve_custom_bin(persona.cli_command)
        if not binary:
            return RunResult(
                codename=persona.codename,
                provider=self.provider_kind,
                model=persona.model,
                success=False,
                parsed_output=None,
                raw_stdout="",
                raw_stderr="",
                duration_seconds=time.monotonic() - start,
                error=f"Custom CLI binary not found: {persona.cli_command!r}",
            )

        schema_json = json.dumps(
            export_strict_json_schema(request.output_schema),
            ensure_ascii=False,
            indent=2,
        )
        full_prompt = (
            f"{request.system_prompt}\n\n"
            f"{request.user_prompt}\n\n"
            "Return ONLY a single valid JSON object conforming strictly to this JSON Schema:\n"
            f"{schema_json}"
        )

        raw_args = list(persona.cli_args or [])
        uses_prompt_placeholder = any("{prompt}" in arg for arg in raw_args)
        expanded_args = [
            arg.replace("{prompt}", full_prompt)
            .replace("{model}", persona.model or "")
            .replace("{cwd}", str(request.target_dir))
            for arg in raw_args
        ]
        stdin_text = None if uses_prompt_placeholder else full_prompt

        win_cmd_limit = (
            7_000 if binary.lower().endswith((".cmd", ".bat")) else 24_000
        )
        if (
            uses_prompt_placeholder
            and sys.platform == "win32"
            and sum(len(a) for a in expanded_args) > win_cmd_limit
        ):
            filtered_args: list[str] = []
            short_prompt_flags = {"-p", "-t", "-x", "--message", "--prompt"}
            for raw_arg in raw_args:
                if "{prompt}" in raw_arg:
                    if filtered_args and filtered_args[-1] in short_prompt_flags:
                        filtered_args.pop()
                    continue
                filtered_args.append(
                    raw_arg.replace("{model}", persona.model or "").replace(
                        "{cwd}", str(request.target_dir)
                    )
                )
            expanded_args = filtered_args
            stdin_text = full_prompt
            await emit_progress(
                request.on_progress,
                ProgressEvent(
                    codename=persona.codename,
                    kind="status",
                    summary="Uzun prompt stdin üzerinden aktarılıyor",
                ),
            )

        cmd = build_windows_cmd(binary, expanded_args)

        await emit_progress(
            request.on_progress,
            ProgressEvent(
                codename=persona.codename,
                kind="status",
                summary=f"Özel CLI başlatılıyor: {Path(binary).name}",
            ),
        )

        async def _on_stdout(line: str) -> None:
            stripped = line.strip()
            if stripped:
                await emit_progress(
                    request.on_progress,
                    ProgressEvent(
                        codename=persona.codename,
                        kind="message",
                        summary=stripped[:140],
                    ),
                )

        try:
            rc, stdout, stderr = await run_subprocess_streaming(
                cmd,
                cwd=request.target_dir,
                stdin_text=stdin_text,
                timeout_seconds=request.timeout_seconds,
                idle_timeout_seconds=request.idle_timeout_seconds,
                on_stdout_line=_on_stdout,
            )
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

        if rc != 0:
            err_msg = (stderr or stdout).strip()[:500] or f"Exit code {rc}"
            return RunResult(
                codename=persona.codename,
                provider=self.provider_kind,
                model=persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=stdout,
                raw_stderr=stderr,
                duration_seconds=time.monotonic() - start,
                error=f"{Path(binary).name} exited with code {rc}: {err_msg}",
            )

        try:
            parsed = extract_json_payload(stdout, request.output_schema)
        except Exception as exc:
            return RunResult(
                codename=persona.codename,
                provider=self.provider_kind,
                model=persona.model,
                success=False,
                parsed_output=None,
                raw_stdout=stdout,
                raw_stderr=stderr,
                duration_seconds=time.monotonic() - start,
                error=str(exc),
            )

        return RunResult(
            codename=persona.codename,
            provider=self.provider_kind,
            model=persona.model,
            success=True,
            parsed_output=parsed,
            raw_stdout=stdout,
            raw_stderr=stderr,
            duration_seconds=time.monotonic() - start,
        )
