"""Configuration, neutral agent personas, and CLI binary discovery."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProviderKind = Literal[
    "claude",
    "codex",
    "agy",
    "custom_cli",
    "openai_api",
    "anthropic_api",
    "gemini_api",
]

BUILTIN_CLI_PROVIDERS: tuple[ProviderKind, ...] = ("claude", "codex", "agy")
API_PROVIDERS: tuple[ProviderKind, ...] = ("openai_api", "anthropic_api", "gemini_api")


class AgentPersona(BaseModel):
    """Maps a neutral codename (shown to peers) to a real provider/model."""

    model_config = ConfigDict(extra="forbid")

    codename: str
    provider: ProviderKind
    model: str | None = None
    effort: str | None = None
    enabled: bool = True
    cli_command: str | None = None
    cli_args: list[str] = Field(default_factory=list)
    api_base_url: str | None = None
    api_key_env: str | None = None
    api_key_id: str | None = None


def get_active_team(team: list[AgentPersona]) -> list[AgentPersona]:
    """Return only enabled team members in roster order."""
    return [p for p in team if p.enabled]


def _get_env(primary: str, legacy: str) -> str | None:
    """Read CAIRENSUS_* env var first, falling back to legacy CONSENSUS_*."""
    val = os.environ.get(primary)
    if val is not None and val.strip():
        return val.strip()
    legacy_val = os.environ.get(legacy)
    if legacy_val is not None and legacy_val.strip():
        return legacy_val.strip()
    return None


DEFAULT_TEAM: list[AgentPersona] = [
    AgentPersona(
        codename="Atlas",
        provider="claude",
        model=_get_env("CAIRENSUS_DEFAULT_CLAUDE_MODEL", "CONSENSUS_DEFAULT_CLAUDE_MODEL") or "claude-opus-5-6",
        effort="medium",
    ),
    AgentPersona(
        codename="Nova",
        provider="codex",
        model=_get_env("CAIRENSUS_DEFAULT_CODEX_MODEL", "CONSENSUS_DEFAULT_CODEX_MODEL") or "gpt-6.3-astra",
        effort="medium",
    ),
    AgentPersona(
        codename="Orion",
        provider="agy",
        model=_get_env("CAIRENSUS_DEFAULT_AGY_MODEL", "CONSENSUS_DEFAULT_AGY_MODEL") or "gemini-4-neon-medium",
        effort="medium",
    ),
]


def get_default_db_path() -> Path:
    """Return the persistent SQLite DB path for standalone and dev runs."""
    override = _get_env("CAIRENSUS_DB_PATH", "CONSENSUS_DB_PATH")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return (Path(local_app_data) / "Consensus" / "consensus.db").resolve()
    return (Path.home() / ".consensus" / "consensus.db").resolve()


def _resolve_binary(
    env_var: str,
    which_names: list[str],
    fallbacks: list[Path],
    *,
    primary_env_var: str | None = None,
) -> str | None:
    override = (
        _get_env(primary_env_var, env_var)
        if primary_env_var
        else os.environ.get(env_var)
    )
    if override:
        override_path = Path(override)
        if override_path.exists():
            return str(override_path)
        found_override = shutil.which(override)
        if found_override:
            return found_override
        return None

    for name in which_names:
        found = shutil.which(name)
        if found:
            return found

    for candidate in fallbacks:
        if candidate.exists():
            return str(candidate)

    return None


def find_claude_bin() -> str | None:
    """Locate the Claude Code CLI binary."""
    return _resolve_binary(
        env_var="CONSENSUS_CLAUDE_BIN",
        primary_env_var="CAIRENSUS_CLAUDE_BIN",
        which_names=["claude"],
        fallbacks=[Path.home() / ".local" / "bin" / "claude.exe"],
    )


def find_codex_bin() -> str | None:
    """Locate the OpenAI Codex CLI binary (preferring .cmd over .ps1 on Windows)."""
    return _resolve_binary(
        env_var="CONSENSUS_CODEX_BIN",
        primary_env_var="CAIRENSUS_CODEX_BIN",
        which_names=["codex.cmd", "codex"],
        fallbacks=[
            Path.home() / "AppData" / "Roaming" / "npm" / "codex.cmd",
            Path.home() / "AppData" / "Roaming" / "npm" / "codex.ps1",
        ],
    )


def find_agy_bin() -> str | None:
    """Locate the Antigravity CLI binary."""
    return _resolve_binary(
        env_var="CONSENSUS_AGY_BIN",
        primary_env_var="CAIRENSUS_AGY_BIN",
        which_names=["agy"],
        fallbacks=[Path.home() / ".gemini" / "bin" / "agy.exe"],
    )


def find_provider_bin(provider: ProviderKind) -> str | None:
    """Dispatch binary discovery by provider kind."""
    if provider == "claude":
        return find_claude_bin()
    if provider == "codex":
        return find_codex_bin()
    if provider == "agy":
        return find_agy_bin()
    if provider in ("custom_cli", "openai_api", "anthropic_api", "gemini_api"):
        return None
    raise ValueError(f"Unknown provider: {provider!r}")
