<p align="center">
  <img src="../../assets/readme/hero.svg" width="100%"
       alt="Cairensus — Lokal, skrivskyddad plattform för flermodells-audit, planering och playbooks">
</p>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="./README.tr.md">Türkçe</a> ·
  <a href="./README.fr.md">Français</a> ·
  <a href="./README.de.md">Deutsch</a> ·
  <a href="./README.sv.md"><b>Svenska</b></a> ·
  <a href="./README.ru.md">Русский</a> ·
  <a href="./README.zh.md">中文</a> ·
  <a href="./README.hi.md">हिन्दी</a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <a href="../../LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus** är en **local-first**, **skrivskyddad** orkestreringsplattform med **neutrala kodnamn** för kodgranskning, åtgärdsplanering och projekt-playbooks med flera AI-modeller på en gemensam **Blackboard**.

<p align="center">
  <img src="../../assets/readme/architecture.svg" width="100%"
       alt="Trestegs Blackboard-konsensuspipeline">
</p>

## Huvudfunktioner

- **Strikt skrivskydd:** Inga ändringar görs i målrepot; `.md`, `.planning/` och loggfiler exkluderas automatiskt.
- **Strikt konsensusport & enhälligt godkännande:** Kvarstående `DISAGREE` blockerar automatisk syntes (`deadlock_review`).
- **Teamhantering under pågående session:** Inaktivera tillfälligt en modell med slut på kvot utan att förlora tidigare faser.
- **Live-konsol & telemetri:** Verktygsanrop, tokens, kontextfyllnad (`0–100%`), kvoter och fas-timers i realtid.
- **Web-UI på 8 språk:** English, Türkçe, Français, Deutsch, Svenska, Русский, 中文 och हिन्दी.

## Snabbstart

```powershell
uv sync
pnpm --dir web install
pnpm --dir web run build
uv tool install --force --editable .
cairensus
```

## Licens och citering

Licensierad under **[CC BY-NC 4.0](../../LICENSE)**. Icke-kommersiell forskning och utbildning är tillåten med **obligatorisk hänvisning** till **Cairensus** (`mberkanbicer`, `https://github.com/mberkanbicer/cairansus`). Se [`CITATION.cff`](../../CITATION.cff).
