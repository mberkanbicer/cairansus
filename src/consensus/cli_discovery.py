"""Discover installed local AI/coding CLIs for one-click addition to the Cairensus team."""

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
        "read_only_verified": True,
        "descriptions": {
            "tr": "Anthropic resmi CLI ajanı (salt-okunur plan modu, abonelik OAuth)",
            "en": "Official Anthropic CLI agent (read-only plan mode, subscription OAuth)",
            "fr": "Agent CLI officiel Anthropic (mode plan lecture seule, OAuth)",
            "de": "Offizieller Anthropic-CLI-Agent (Nur-Lese-Planmodus, OAuth)",
            "sv": "Officiell Anthropic CLI-agent (skrivskyddat planläge, OAuth)",
            "ru": "Официальный CLI-агент Anthropic (режим только чтение, OAuth)",
            "zh": "Anthropic 官方 CLI 代理（只读计划模式，订阅 OAuth）",
            "hi": "आधिकारिक Anthropic CLI एजेंट (रीड-ओनली प्लान मोड, OAuth)",
        },
    },
    {
        "id": "codex",
        "name": "OpenAI Codex CLI",
        "names": ["codex.cmd", "codex"],
        "suggested_provider": "codex",
        "suggested_codename": "Nova",
        "suggested_args": [],
        "suggested_model": "gpt-6.3-astra",
        "read_only_verified": True,
        "descriptions": {
            "tr": "OpenAI resmi Codex CLI ajanı (salt-okunur sandbox + MCP, abonelik OAuth)",
            "en": "Official OpenAI Codex CLI agent (read-only sandbox + MCP, subscription OAuth)",
            "fr": "Agent CLI officiel OpenAI Codex (sandbox lecture seule + MCP, OAuth)",
            "de": "Offizieller OpenAI Codex CLI-Agent (Nur-Lese-Sandbox + MCP, OAuth)",
            "sv": "Officiell OpenAI Codex CLI-agent (skrivskyddad sandbox + MCP, OAuth)",
            "ru": "Официальный CLI-агент OpenAI Codex (песочница только для чтения + MCP)",
            "zh": "OpenAI 官方 Codex CLI 代理（只读沙箱 + MCP，订阅 OAuth）",
            "hi": "आधिकारिक OpenAI Codex CLI एजेंट (रीड-ओनली सैंडबॉक्स + MCP, OAuth)",
        },
    },
    {
        "id": "agy",
        "name": "Antigravity CLI",
        "names": ["agy"],
        "suggested_provider": "agy",
        "suggested_codename": "Orion",
        "suggested_args": [],
        "suggested_model": "gemini-4-neon-medium",
        "read_only_verified": True,
        "descriptions": {
            "tr": "Google Antigravity yerel ajan CLI (salt-okunur plan + sandbox)",
            "en": "Google Antigravity local agent CLI (read-only plan + sandbox)",
            "fr": "CLI local Google Antigravity (mode plan lecture seule + sandbox)",
            "de": "Lokale Google Antigravity CLI (Nur-Lese-Plan + Sandbox)",
            "sv": "Google Antigravity lokal agent-CLI (skrivskyddad plan + sandbox)",
            "ru": "Локальный CLI-агент Google Antigravity (план только для чтения + песочница)",
            "zh": "Google Antigravity 本地代理 CLI（只读计划 + 沙箱）",
            "hi": "Google Antigravity स्थानीय एजेंट CLI (रीड-ओनली प्लान + सैंडबॉक्स)",
        },
    },
    {
        "id": "gemini",
        "name": "Gemini CLI",
        "names": ["gemini"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "GeminiCLI",
        "suggested_args": ["--sandbox", "-p", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Google Gemini açık kaynak terminal ajanı (salt-okunur bayrakları doğrulayın)",
            "en": "Google Gemini open-source terminal agent (verify read-only flags)",
            "fr": "Agent terminal open-source Google Gemini (vérifiez les options lecture seule)",
            "de": "Open-Source-Terminalagent Google Gemini (Nur-Lese-Flags prüfen)",
            "sv": "Google Gemini terminalagent med öppen källkod (verifiera skrivskydd)",
            "ru": "Открытый терминальный агент Google Gemini (проверьте флаги только-чтения)",
            "zh": "Google Gemini 开源终端代理（请确认只读参数）",
            "hi": "Google Gemini ओपन-सोर्स टर्मिनल एजेंट (रीड-ओनली फ़्लैग जाँचें)",
        },
    },
    {
        "id": "ollama",
        "name": "Ollama CLI",
        "names": ["ollama"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Ollama",
        "suggested_args": ["run", "{model}"],
        "suggested_model": "qwen2.5-coder:14b",
        "read_only_verified": True,
        "descriptions": {
            "tr": "Tamamen yerel çalışan açık kaynak LLM CLI (dosya yazma aracı yok)",
            "en": "Fully local open-source LLM CLI (no file write tools)",
            "fr": "CLI LLM open-source 100 % local (sans écriture disque)",
            "de": "Vollständig lokale Open-Source-LLM-CLI (keine Schreibwerkzeuge)",
            "sv": "Helt lokal LLM-CLI med öppen källkod (inga skrivverktyg)",
            "ru": "Полностью локальный открытый LLM CLI (без записи файлов)",
            "zh": "完全本地运行的开源 LLM CLI（无文件写入工具）",
            "hi": "पूर्णतः स्थानीय ओपन-सोर्स LLM CLI (कोई फ़ाइल लेखन टूल नहीं)",
        },
    },
    {
        "id": "aider",
        "name": "Aider CLI",
        "names": ["aider"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Aider",
        "suggested_args": [
            "--chat-mode",
            "ask",
            "--no-auto-commits",
            "--yes-always",
            "--message",
            "{prompt}",
        ],
        "suggested_model": None,
        "read_only_verified": True,
        "descriptions": {
            "tr": "Git farkındalıklı terminal asistanı (salt-okunur ask modu, commit kapalı)",
            "en": "Git-aware terminal assistant (read-only ask mode, auto-commits disabled)",
            "fr": "Assistant terminal Git (mode ask lecture seule, commits désactivés)",
            "de": "Git-fähiger Terminalassistent (Nur-Lese-Ask-Modus, kein Auto-Commit)",
            "sv": "Git-medveten terminalassistent (skrivskyddat ask-läge, inga auto-commits)",
            "ru": "Терминальный ассистент с поддержкой Git (режим ask, без коммитов)",
            "zh": "支持 Git 的终端助手（只读 ask 模式，禁用自动提交）",
            "hi": "Git-सक्षम टर्मिनल सहायक (रीड-ओनली ask मोड, ऑटो-कमिट बंद)",
        },
    },
    {
        "id": "opencode",
        "name": "OpenCode CLI",
        "names": ["opencode"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "OpenCode",
        "suggested_args": ["run", "--agent", "plan", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Açık kaynak çok sağlayıcılı terminal ajanı (plan ajanı; salt-okunur izni doğrulayın)",
            "en": "Open-source multi-provider terminal agent (plan agent; verify read-only config)",
            "fr": "Agent terminal multi-fournisseurs (agent plan ; vérifiez la lecture seule)",
            "de": "Multi-Provider-Terminalagent (Plan-Agent; Nur-Lese-Rechte prüfen)",
            "sv": "Terminalagent för flera leverantörer (plan-agent; verifiera skrivskydd)",
            "ru": "Открытый мультипровайдерный CLI-агент (проверьте права только-чтения)",
            "zh": "开源多提供商终端代理（计划模式；请核实只读权限）",
            "hi": "ओपन-सोर्स मल्टी-प्रोवाइडर टर्मिनल एजेंट (रीड-ओनली अनुमति जाँचें)",
        },
    },
    {
        "id": "qwen",
        "name": "Qwen Code CLI",
        "names": ["qwen"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Qwen",
        "suggested_args": ["-p", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Alibaba Qwen Code terminal ajanı (salt-okunur bayrakları doğrulayın)",
            "en": "Alibaba Qwen Code terminal agent (verify read-only flags)",
            "fr": "Agent terminal Alibaba Qwen Code (vérifiez les options lecture seule)",
            "de": "Alibaba Qwen Code Terminalagent (Nur-Lese-Flags prüfen)",
            "sv": "Alibaba Qwen Code terminalagent (verifiera skrivskydd)",
            "ru": "Терминальный агент Alibaba Qwen Code (проверьте флаги только-чтения)",
            "zh": "阿里巴巴 Qwen Code 终端代理（请确认只读参数）",
            "hi": "Alibaba Qwen Code टर्मिनल एजेंट (रीड-ओनली फ़्लैग जाँचें)",
        },
    },
    {
        "id": "goose",
        "name": "Goose CLI",
        "names": ["goose"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Goose",
        "suggested_args": ["run", "--no-session", "-t", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Block Goose genişletilebilir ajan CLI (yazma uzantılarını kapalı tutun)",
            "en": "Block Goose extensible agent CLI (keep write extensions disabled)",
            "fr": "CLI extensible Block Goose (gardez les extensions d'écriture désactivées)",
            "de": "Erweiterbare Block-Goose-CLI (Schreiberweiterungen deaktivieren)",
            "sv": "Utbyggbar Block Goose CLI (håll skrivtillägg avstängda)",
            "ru": "Расширяемый CLI-агент Block Goose (отключите расширения записи)",
            "zh": "Block Goose 可扩展代理 CLI（请保持写入扩展关闭）",
            "hi": "Block Goose एक्सटेंसिबल एजेंट CLI (लेखन एक्सटेंशन बंद रखें)",
        },
    },
    {
        "id": "cline",
        "name": "Cline CLI",
        "names": ["cline"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Cline",
        "suggested_args": ["--mode", "plan", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Cline terminal ajanı (otomatik onay kapalı, plan modu; salt-okunur ayarı doğrulayın)",
            "en": "Cline terminal agent (plan mode without auto-approve; verify read-only config)",
            "fr": "Agent terminal Cline (mode plan sans auto-approbation ; vérifiez la lecture seule)",
            "de": "Cline-Terminalagent (Planmodus ohne Auto-Freigabe; Nur-Lese-Konfig prüfen)",
            "sv": "Cline terminalagent (planläge utan auto-godkännande; verifiera skrivskydd)",
            "ru": "Терминальный агент Cline (режим plan без авто-подтверждения)",
            "zh": "Cline 终端代理（非自动批准的计划模式；请核实只读配置）",
            "hi": "Cline टर्मिनल एजेंट (बिना ऑटो-अप्रूव प्लान मोड; रीड-ओनली जाँचें)",
        },
    },
    {
        "id": "copilot",
        "name": "GitHub Copilot CLI",
        "names": ["copilot"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Copilot",
        "suggested_args": ["-p", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "GitHub Copilot terminal ajanı (salt-okunur araç iznini doğrulayın)",
            "en": "GitHub Copilot terminal agent (verify read-only tool permissions)",
            "fr": "Agent terminal GitHub Copilot (vérifiez les permissions lecture seule)",
            "de": "GitHub Copilot Terminalagent (Nur-Lese-Berechtigungen prüfen)",
            "sv": "GitHub Copilot terminalagent (verifiera skrivskyddade behörigheter)",
            "ru": "Терминальный агент GitHub Copilot (проверьте права только-чтения)",
            "zh": "GitHub Copilot 终端代理（请确认只读工具权限）",
            "hi": "GitHub Copilot टर्मिनल एजेंट (रीड-ओनली टूल अनुमतियाँ जाँचें)",
        },
    },
    {
        "id": "llm",
        "name": "SimonW llm CLI",
        "names": ["llm"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "LLM",
        "suggested_args": ["-m", "{model}"],
        "suggested_model": None,
        "read_only_verified": True,
        "descriptions": {
            "tr": "Çok sağlayıcılı Python llm komut satırı aracı (dosya yazmaz)",
            "en": "Multi-provider Python llm CLI tool (no file write tools)",
            "fr": "Outil CLI Python llm multi-fournisseurs (sans écriture disque)",
            "de": "Multi-Provider Python llm CLI-Tool (keine Schreibwerkzeuge)",
            "sv": "Python llm CLI-verktyg för flera leverantörer (skriver inga filer)",
            "ru": "Мультипровайдерный Python CLI llm (без записи файлов)",
            "zh": "多提供商 Python llm 命令行工具（不修改文件）",
            "hi": "मल्टी-प्रोवाइडर Python llm CLI टूल (फ़ाइल नहीं लिखता)",
        },
    },
    {
        "id": "sgpt",
        "name": "ShellGPT",
        "names": ["sgpt"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "ShellGPT",
        "suggested_args": ["{prompt}"],
        "suggested_model": None,
        "read_only_verified": True,
        "descriptions": {
            "tr": "Hafif terminal GPT istemcisi (salt-okunur metin yanıtı)",
            "en": "Lightweight terminal GPT client (text-only response)",
            "fr": "Client GPT terminal léger (réponse texte uniquement)",
            "de": "Leichtgewichtiger Terminal-GPT-Client (nur Textausgabe)",
            "sv": "Lättviktig terminal-GPT-klient (endast textsvar)",
            "ru": "Лёгкий терминальный GPT-клиент (только текстовый вывод)",
            "zh": "轻量级终端 GPT 客户端（仅文本输出）",
            "hi": "हल्का टर्मिनल GPT क्लाइंट (केवल टेक्स्ट उत्तर)",
        },
    },
    {
        "id": "mods",
        "name": "Charm Mods",
        "names": ["mods"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Mods",
        "suggested_args": [],
        "suggested_model": None,
        "read_only_verified": True,
        "descriptions": {
            "tr": "Stdin tabanlı LLM komut satırı aracı (dosya yazmaz)",
            "en": "Stdin-based LLM CLI pipe tool (no file write tools)",
            "fr": "Outil CLI LLM basé sur stdin (sans écriture disque)",
            "de": "Stdin-basiertes LLM-CLI-Tool (keine Schreibwerkzeuge)",
            "sv": "Stdin-baserat LLM-CLI-verktyg (skriver inga filer)",
            "ru": "Stdin-утилита LLM для терминала (без записи файлов)",
            "zh": "基于 stdin 的 LLM 命令行工具（不修改文件）",
            "hi": "Stdin-आधारित LLM कमांड-लाइन टूल (फ़ाइल नहीं लिखता)",
        },
    },
    {
        "id": "amp",
        "name": "Sourcegraph Amp",
        "names": ["amp"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Amp",
        "suggested_args": ["-x", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Sourcegraph Amp terminal ajanı (salt-okunur yapılandırmayı doğrulayın)",
            "en": "Sourcegraph Amp terminal agent (verify read-only settings)",
            "fr": "Agent terminal Sourcegraph Amp (vérifiez le mode lecture seule)",
            "de": "Sourcegraph Amp Terminalagent (Nur-Lese-Einstellungen prüfen)",
            "sv": "Sourcegraph Amp terminalagent (verifiera skrivskydd)",
            "ru": "Терминальный агент Sourcegraph Amp (проверьте режим только-чтения)",
            "zh": "Sourcegraph Amp 终端代理（请确认只读设置）",
            "hi": "Sourcegraph Amp टर्मिनल एजेंट (रीड-ओनली सेटिंग जाँचें)",
        },
    },
    {
        "id": "cursor-agent",
        "name": "Cursor Agent CLI",
        "names": ["cursor-agent"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Cursor",
        "suggested_args": ["-p", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Cursor terminal ajan arayüzü (salt-okunur izni doğrulayın)",
            "en": "Cursor terminal agent CLI (verify read-only permissions)",
            "fr": "CLI agent terminal Cursor (vérifiez la lecture seule)",
            "de": "Cursor Terminal-Agent-CLI (Nur-Lese-Rechte prüfen)",
            "sv": "Cursor terminalagent-CLI (verifiera skrivskydd)",
            "ru": "Терминальный агент Cursor CLI (проверьте права только-чтения)",
            "zh": "Cursor 终端代理 CLI（请确认只读权限）",
            "hi": "Cursor टर्मिनल एजेंट CLI (रीड-ओनली अनुमति जाँचें)",
        },
    },
    {
        "id": "kiro-cli",
        "name": "Kiro CLI",
        "names": ["kiro-cli"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Kiro",
        "suggested_args": ["chat", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Kiro terminal ajanı (salt-okunur bayrakları doğrulayın)",
            "en": "Kiro terminal agent (verify read-only flags)",
            "fr": "Agent terminal Kiro (vérifiez les options lecture seule)",
            "de": "Kiro Terminalagent (Nur-Lese-Flags prüfen)",
            "sv": "Kiro terminalagent (verifiera skrivskydd)",
            "ru": "Терминальный агент Kiro (проверьте флаги только-чтения)",
            "zh": "Kiro 终端代理（请确认只读参数）",
            "hi": "Kiro टर्मिनल एजेंट (रीड-ओनली फ़्लैग जाँचें)",
        },
    },
    {
        "id": "droid",
        "name": "Factory Droid CLI",
        "names": ["droid"],
        "suggested_provider": "custom_cli",
        "suggested_codename": "Droid",
        "suggested_args": ["exec", "{prompt}"],
        "suggested_model": None,
        "read_only_verified": False,
        "descriptions": {
            "tr": "Factory Droid terminal ajanı (salt-okunur sandbox bayraklarını doğrulayın)",
            "en": "Factory Droid terminal agent (verify read-only sandbox flags)",
            "fr": "Agent terminal Factory Droid (vérifiez les options sandbox lecture seule)",
            "de": "Factory Droid Terminalagent (Nur-Lese-Sandbox prüfen)",
            "sv": "Factory Droid terminalagent (verifiera skrivskyddad sandbox)",
            "ru": "Терминальный агент Factory Droid (проверьте флаги песочницы)",
            "zh": "Factory Droid 终端代理（请确认只读沙箱参数）",
            "hi": "Factory Droid टर्मिनल एजेंट (रीड-ओनली सैंडबॉक्स फ़्लैग जाँचें)",
        },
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


def discover_installed_clis(lang: str = "tr") -> list[dict[str, Any]]:
    """Scan PATH and common user bin directories for installed AI/coding CLIs."""
    lang_code = (lang or "tr").strip().lower()
    discovered: list[dict[str, Any]] = []
    for entry in CLI_CATALOG:
        cli_id = entry["id"]
        if cli_id in ("claude", "codex", "agy"):
            binary = find_provider_bin(cli_id)
        else:
            binary = _find_candidate(entry["names"])
        if binary:
            descs = entry["descriptions"]
            description = descs.get(lang_code) or descs["en"]
            discovered.append({
                "id": cli_id,
                "name": entry["name"],
                "binary_path": binary,
                "suggested_provider": entry["suggested_provider"],
                "suggested_codename": entry["suggested_codename"],
                "suggested_args": list(entry["suggested_args"]),
                "suggested_model": entry["suggested_model"],
                "read_only_verified": bool(entry.get("read_only_verified", False)),
                "description": description,
            })
    return discovered
