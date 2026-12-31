<p align="center">
  <img src="./assets/readme/hero.svg" width="100%"
       alt="Cairensus — Local-first, read-only, neutral-codename multi-model audit, planning, and playbook engine">
</p>

<p align="center">
  <a href="./README.md"><b>English</b></a> ·
  <a href="./docs/readme/README.tr.md">Türkçe</a> ·
  <a href="./docs/readme/README.fr.md">Français</a> ·
  <a href="./docs/readme/README.de.md">Deutsch</a> ·
  <a href="./docs/readme/README.sv.md">Svenska</a> ·
  <a href="./docs/readme/README.ru.md">Русский</a> ·
  <a href="./docs/readme/README.zh.md">中文</a> ·
  <a href="./docs/readme/README.hi.md">हिन्दी</a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <img alt="React + Vite" src="https://img.shields.io/badge/ui-React%20%2B%20Vite-2d7a6c?style=flat-square">
  <img alt="SQLite WAL" src="https://img.shields.io/badge/db-SQLite%20WAL-b87324?style=flat-square">
  <img alt="Read-Only Isolation" src="https://img.shields.io/badge/mode-read--only-3d8b4f?style=flat-square">
  <a href="./LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus** is a local-first, **read-only**, and **neutral-codename** multi-model research, code audit, implementation planning, and project playbook orchestration platform.

It brings subscription-backed CLIs (`claude`, `codex`, `agy`), auto-discovered custom CLIs, and API-key models (`openai_api`, `anthropic_api`, `gemini_api`) together on a shared **Blackboard**. Models never see each other's real provider or model identity — they debate strictly under neutral codenames (`Atlas`, `Nova`, `Orion`, or your custom roster) with code evidence until reaching unanimous consensus.

---

<p align="center">
  <img src="./assets/readme/architecture.svg" width="100%"
       alt="Three-Phase Blackboard Consensus Pipeline: Local Repo feeds Deep Audit, Action Plan, and Project Playbook, each guarded by Blind R1, Cross-Critique, Revision, strict DISAGREE gate, and Unanimous Sign-Off">
</p>

## Why Cairensus?

| Capability | What It Delivers |
| :--- | :--- |
| **Read-Only & Fresh Analysis** | Zero writes to the target repository. `.md`/`.mdx`/`.planning/`, log, and data files are excluded automatically; extra read-only folders require explicit opt-in at session creation. |
| **Neutral Codenames (Anti-Bias)** | Models never see real provider/model names and execute Round 1 blindly in parallel. |
| **Strict Consensus Gate & Sign-Off** | Remaining `DISAGREE` items block auto-synthesis (`deadlock_review`). Every synthesized artifact requires unanimous peer sign-off and revision loops. |
| **Flexible Roster & Mid-Session Toggle** | Auto-discover local CLIs or add API models. If a model hits a 5-hour/weekly quota limit, disable it **mid-session** without losing prior phase reports and re-enable it when refreshed. |
| **Live Console, Quota & Telemetry** | Real-time tool calls, thinking events, cumulative token usage, single-turn context fill (`0–100%`), 5h/7d quota deltas, and live ticking per-phase/total timers. |
| **Activity-Aware Timeout & Auto-Retry** | Claude partial message streaming (`--include-partial-messages`), `600s` idle / `1800s` max timeout watchdog, and 1× auto-retry on empty/invalid JSON across all providers. |
| **Copy-Paste Project Playbook** | Phase 3 produces `TASK_LIST.md`, `CHECKLIST.md`, `TECH_STACK.md`, `WORKFLOWS.md`, `PROJECT_RULES.md`, and `.agents/skills/<slug>/SKILL.md` with per-file copy & download. |
| **8-Language Web UI & Docs** | Switch the Web UI directly between English, Türkçe, Français, Deutsch, Svenska, Русский, 中文, and हिन्दी. |

---

## Quickstart

```powershell
# 1. Install Python dependencies
uv sync

# 2. Build the Web UI bundle
pnpm --dir web install
pnpm --dir web run build

# 3. Install standalone CLI globally (provides `cairensus` and `consensus`)
uv tool install --force --editable .

# 4. Launch
cairensus
```

Useful flags:

```powershell
cairensus --host 127.0.0.1 --port 8000 --no-browser
cairensus --db C:\path\custom.db
```

## Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `CONSENSUS_DB_PATH` | `%LOCALAPPDATA%\Consensus\consensus.db` | Persistent SQLite (WAL) database path |
| `CONSENSUS_TIMEOUT_SECONDS` | `1800` | Maximum timeout per model call (seconds) |
| `CONSENSUS_IDLE_TIMEOUT_SECONDS` | `600` | Activity/output idle timeout (seconds) |

## Security & Privacy

- `.env*`, `*.db*`, `*.sqlite*`, `.consensus/`, `*.pem`, `*.key`, `secrets/`, `credentials*`, and logs are excluded via `.gitignore`.
- Saved API keys stay strictly inside your local SQLite database, masked in API responses, and never logged.
- Repository reads are sandboxed to the selected target directory unless extra directories are explicitly approved.

## Development & Tests

```powershell
uv run --no-sync pytest -v
pnpm --dir web run build
```

## License & Citation

Licensed under **[Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)](./LICENSE)**.

- **Permitted:** Non-commercial academic, educational, and research use, adaptation, and sharing.
- **Required:** Mandatory attribution to **Cairensus** (`mberkanbicer`, `https://github.com/mberkanbicer/cairansus`).
- **Prohibited without permission:** Commercial use.

Please cite this repository using [`CITATION.cff`](./CITATION.cff) or the BibTeX entry below:

```bibtex
@software{cairensus_2026,
  author  = {mberkanbicer},
  title   = {Cairensus: Local-First Multi-Model Audit, Planning \& Playbook Consensus Engine},
  year    = {2026},
  version = {1.0.0},
  license = {CC-BY-NC-4.0},
  url     = {https://github.com/mberkanbicer/cairansus}
}
```
