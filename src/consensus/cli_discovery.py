"""Discover installed local AI/coding CLIs for one-click addition to the Consensus team."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from consensus.config import find_provider_bin

_EXTRA_BIN_DIRS = (
    Path.home() / ".local" / "bin",
    Path.home() / "AppData" / "Roaming" / "npm",
    Path.home() / ".gemini" / "bin",
    Path.home() / ".cargo" / "bin",
    Path.home() / "go" / "bin",
)

_WIN_EXTS = (".exe", ".cmd", ".bat", ".ps1", "")

CLI_CATALOG: list[dict[str, Any]] = [
    {
        "id": "claude",
        "name": "Claude Code CLI",
        "names": ["claude"],
        "suggested_provider": "claude",
        "suggested_codename": "Atlas",
        "suggested_args": [],
        "suggested_model": "claude-opus-5-6",
        "description": "Anthropic resmi CLI ajanı (abonelik OAuth)",
    },
    {
        "id": "codex",
        "name": "OpenAI Codex CLI",
        "names": ["codex.cmd", "codex"],
        "suggested_provider": "codex",
        "suggested_codename": "Nova",
        "suggested_args": [],
        "suggested_model": "gpt-6.3-astra",
        "description": "OpenAI resmi Codex CLI ajanı (abonelik OAuth)",
    },
    {
        "id": "agy",
        "name": "Antigravity CLI",
        "names": ["agy"],
        "suggested_provider": "agy",
        "suggested_codename": "Orion",
        "suggested_args": [],
        "suggested_model": "gemini-4-neon-medium",
        "description": "Google Antigravity yerel ajan CLI",
    },
    {
        "id": "gemini",
        "name": "Gemini CLI",
        "names": ["gemini"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "GeminiCLI",
        "suggested_args": ["-p", "{prompt}"],
        "suggested_model": None,
        "description": "Google Gemini açık kaynak terminal ajanı",
    },
    {
        "id": "ollama",
        "name": "Ollama CLI",
        "names": ["ollama"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Ollama",
        "suggested_args": ["run", "{model}"],
        "suggested_model": "qwen2.5-coder:14b",
        "description": "Tamamen yerel çalışan açık kaynak LLM CLI",
    },
    {
        "id": "aider",
        "name": "Aider CLI",
        "names": ["aider"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Aider",
        "suggested_args": ["--message", "{prompt}"],
        "suggested_model": None,
        "description": "Git farkındalıklı terminal kodlama asistanı",
    },
    {
        "id": "opencode",
        "name": "OpenCode CLI",
        "names": ["opencode"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "OpenCode",
        "suggested_args": ["run", "{prompt}"],
        "suggested_model": None,
        "description": "Açık kaynak çok sağlayıcılı terminal ajanı",
    },
    {
        "id": "qwen",
        "name": "Qwen Code CLI",
        "names": ["qwen"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Qwen",
        "suggested_args": ["-p", "{prompt}"],
        "suggested_model": None,
        "description": "Alibaba Qwen Code terminal ajanı",
    },
    {
        "id": "goose",
        "name": "Goose CLI",
        "names": ["goose"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Goose",
        "suggested_args": ["run", "-t", "{prompt}"],
        "suggested_model": None,
        "description": "Block Goose genişletilebilir ajan CLI",
    },
    {
        "id": "cline",
        "name": "Cline CLI",
        "names": ["cline"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Cline",
        "suggested_args": ["-y", "{prompt}"],
        "suggested_model": None,
        "description": "Cline başsız (headless) terminal ajanı",
    },
    {
        "id": "copilot",
        "name": "GitHub Copilot CLI",
        "names": ["copilot"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Copilot",
        "suggested_args": ["-p", "{prompt}"],
        "suggested_model": None,
        "description": "GitHub Copilot terminal ajanı",
    },
    {
        "id": "llm",
        "name": "SimonW llm CLI",
        "names": ["llm"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "LLM",
        "suggested_args": ["-m", "{model}"],
        "suggested_model": None,
        "description": "Çok sağlayıcılı Python llm komut satırı aracı",
    },
    {
        "id": "sgpt",
        "name": "ShellGPT",
        "names": ["sgpt"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "ShellGPT",
        "suggested_args": ["{prompt}"],
        "suggested_model": None,
        "description": "Hafif terminal GPT istemcisi",
    },
    {
        "id": "mods",
        "name": "Charm Mods",
        "names": ["mods"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Mods",
        "suggested_args": [],
        "suggested_model": None,
        "description": "Stdin tabanlı LLM komut satırı aracı",
    },
    {
        "id": "amp",
        "name": "Sourcegraph Amp",
        "names": ["amp"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Amp",
        "suggested_args": ["-x", "{prompt}"],
        "suggested_model": None,
        "description": "Sourcegraph Amp terminal ajanı",
    },
    {
        "id": "cursor-agent",
        "name": "Cursor Agent CLI",
        "names": ["cursor-agent"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Cursor",
        "suggested_args": ["-p", "{prompt}"],
        "suggested_model": None,
        "description": "Cursor terminal ajan arayüzü",
    },
    {
        "id": "kiro-cli",
        "name": "Kiro CLI",
        "names": ["kiro-cli"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Kiro",
        "suggested_args": ["chat", "{prompt}"],
        "suggested_model": None,
        "description": "Kiro terminal ajanı",
    },
    {
        "id": "droid",
        "name": "Factory Droid CLI",
        "names": ["droid"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Droid",
        "suggested_args": ["exec", "{prompt}"],
        "suggested_model": None,
        "description": "Factory Droid terminal ajanı",
    },
]


def _find_candidate(names: list[str]) -> str | None:
    for name in names:
        found = shutil.which(name)
        if found:
            return str(Path(found).resolve())
    for directory in _EXTRA_BIN_DIRS:
        if not directory.is_dir():
            continue
        for name in names:
            for ext in _WIN_EXTS:
                candidate = directory / (name if name.endswith(ext) or not ext else f"{name}{ext}")
                if candidate.is_file():
                    return str(candidate.resolve())
    return None


def discover_installed_clis() -> list[dict[str, Any]]:
    """Scan PATH and common user bin directories for installed AI/coding CLIs."""
    discovered: list[dict[str, Any]] = []
    for entry in CLI_CATALOG:
        cli_id = entry["id"]
        if cli_id in ("claude", "codex", "agy"):
            binary = find_provider_bin(cli_id)
        else:
            binary = _find_candidate(entry["names"])
        if binary:
            discovered.append({
                "id": cli_id,
                "name": entry["name"],
                "binary_path": binary,
                "suggested_provider": entry["suggested_provider"],
                "suggested_codename": entry["suggested_codename"],
                "suggested_args": list(entry["suggested_args"]),
                "suggested_model": entry["suggested_model"],
                "description": entry["description"],
            })
    return discovered
