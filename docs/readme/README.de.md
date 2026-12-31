<p align="center">
  <img src="../../assets/readme/hero.svg" width="100%"
       alt="Cairensus — Lokale, schreibgeschützte Multi-Modell-Plattform für Code-Audits, Planung und Playbooks">
</p>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="./README.tr.md">Türkçe</a> ·
  <a href="./README.fr.md">Français</a> ·
  <a href="./README.de.md"><b>Deutsch</b></a> ·
  <a href="./README.sv.md">Svenska</a> ·
  <a href="./README.ru.md">Русский</a> ·
  <a href="./README.zh.md">中文</a> ·
  <a href="./README.hi.md">हिन्दी</a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <a href="../../LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus** ist eine **local-first**, **schreibgeschützte** Multi-Modell-Orchestrierungsplattform mit **neutralen Codenamen** für Code-Audits, Umsetzungsplanung und Projekt-Playbooks auf einem gemeinsamen **Blackboard**.

<p align="center">
  <img src="../../assets/readme/architecture.svg" width="100%"
       alt="Dreistufige Blackboard-Konsens-Pipeline">
</p>

## Kernfunktionen

- **Schreibgeschützte Isolation:** Keine Änderungen am Ziel-Repository; `.md`, `.planning/` und Log-Dateien werden automatisch ausgeschlossen.
- **Strenges Konsens-Gate & einstimmige Freigabe:** Offene `DISAGREE`-Punkte blockieren die automatische Synthese (`deadlock_review`).
- **Flexible Teamsteuerung in der Sitzung:** Modelle mit erschöpftem Kontingent lassen sich ohne Verlust früherer Phasen pausieren und später reaktivieren.
- **Live-Konsole & Telemetrie:** Echtzeit-Tool-Aufrufe, Tokens, Kontextauslastung (`0–100%`), Kontingente und Phasen-Timer.
- **Web-UI in 8 Sprachen:** English, Türkçe, Français, Deutsch, Svenska, Русский, 中文 und हिन्दी.

## Schnellstart

```powershell
uv sync
pnpm --dir web install
pnpm --dir web run build
uv tool install --force --editable .
cairensus
```

## Lizenz & Zitierung

Lizenziert unter **[CC BY-NC 4.0](../../LICENSE)**. Nicht-kommerzielle Forschungs- und Bildungsnutzung ist mit **verpflichtender Namensnennung** von **Cairensus** (`mberkanbicer`, `https://github.com/mberkanbicer/cairansus`) erlaubt. Siehe [`CITATION.cff`](../../CITATION.cff).
