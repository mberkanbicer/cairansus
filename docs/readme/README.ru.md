<p align="center">
  <img src="../../assets/readme/hero.svg" width="100%"
       alt="Cairensus — Локальная платформа только для чтения для мультимодельного аудита, планирования и playbook">
</p>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="./README.tr.md">Türkçe</a> ·
  <a href="./README.fr.md">Français</a> ·
  <a href="./README.de.md">Deutsch</a> ·
  <a href="./README.sv.md">Svenska</a> ·
  <a href="./README.ru.md"><b>Русский</b></a> ·
  <a href="./README.zh.md">中文</a> ·
  <a href="./README.hi.md">हिन्दी</a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <a href="../../LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus** — это **local-first** платформа **только для чтения** с **нейтральными кодовыми именами** для глубокого аудита кода, совместного планирования и генерации проектных playbooks (`SKILL.md`) на общем **Blackboard**.

<p align="center">
  <img src="../../assets/readme/architecture.svg" width="100%"
       alt="Трёхфазный конвейер консенсуса Blackboard">
</p>

## Ключевые возможности

- **Строгий режим только для чтения:** Никакой записи в целевой репозиторий; `.md`, `.planning/` и лог-файлы исключаются автоматически.
- **Строгий шлюз консенсуса и единогласное одобрение:** Открытые `DISAGREE` блокируют автосинтез (`deadlock_review`).
- **Переключение команды прямо в сессии:** Временно отключайте модель при исчерпании лимита без потери предыдущих фаз.
- **Консоль и телеметрия в реальном времени:** Вызовы инструментов, токены, заполнение контекста (`0–100%`), квоты и таймеры фаз.
- **Веб-интерфейс на 8 языках:** English, Türkçe, Français, Deutsch, Svenska, Русский, 中文 и हिन्दी.

## Быстрый старт

```powershell
uv sync
pnpm --dir web install
pnpm --dir web run build
uv tool install --force --editable .
cairensus
```

## Лицензия и цитирование

Распространяется по лицензии **[CC BY-NC 4.0](../../LICENSE)**. Некоммерческое научное и образовательное использование разрешено с **обязательным указанием авторства** **Cairensus** (`mberkanbicer`, `https://github.com/mberkanbicer/cairansus`). См. [`CITATION.cff`](../../CITATION.cff).
