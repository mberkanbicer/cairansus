<p align="center">
  <img src="../../assets/readme/hero.svg" width="100%"
       alt="Cairensus — Yerel öncelikli, salt-okunur, nötr kod adlı çoklu model analiz, planlama ve proje kiti motoru">
</p>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="./README.tr.md"><b>Türkçe</b></a> ·
  <a href="./README.fr.md">Français</a> ·
  <a href="./README.de.md">Deutsch</a> ·
  <a href="./README.sv.md">Svenska</a> ·
  <a href="./README.ru.md">Русский</a> ·
  <a href="./README.zh.md">中文</a> ·
  <a href="./README.hi.md">हिन्दी</a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <img alt="React + Vite" src="https://img.shields.io/badge/ui-React%20%2B%20Vite-2d7a6c?style=flat-square">
  <img alt="SQLite WAL" src="https://img.shields.io/badge/db-SQLite%20WAL-b87324?style=flat-square">
  <a href="../../LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus**, yerel bilgisayarınızda çalışan, **salt-okunur** ve **nötr kod adlı** çoklu model araştırma, kod denetimi, uygulama planlama ve proje kiti (`playbook` & `SKILL.md`) orkestrasyon platformudur.

`claude`, `codex`, `agy`, otomatik keşfedilen özel CLI araçlarını ve API anahtarlı modelleri (`openai_api`, `anthropic_api`, `gemini_api`) ortak bir **Blackboard** havuzunda buluşturur. Modeller birbirinin gerçek kimliğini görmeden nötr kod adlarıyla (`Atlas`, `Nova`, `Orion` vb.) kanıta dayalı tartışarak oybirliğine ulaşır.

<p align="center">
  <img src="../../assets/readme/architecture.svg" width="100%"
       alt="Cairensus 3 Aşamalı Blackboard Uzlaşı Hattı">
</p>

## Öne Çıkan Özellikler

- **Salt-Okunur & Taze Analiz:** Hedef repoya hiçbir dosya yazılmaz; `.md`, `.planning/`, log ve veri dosyaları hariç tutulur.
- **Sıkı Uzlaşı Kapısı & Zorunlu Eş Onayı:** Gerçek `DISAGREE` varken otomatik senteze geçilmez (`deadlock_review`); her çıktı tüm aktif modellerin oybirliğini gerektirir.
- **Oturum İçi Ekip Yönetimi:** Kotası dolan modeli önceki faz raporlarını kaybetmeden tek tıkla pasifleştirip limit yenilendiğinde yeniden aktifleştirebilirsiniz.
- **Canlı Konsol, Kota & Telemetri:** Araç çağrıları, token toplamı, tek-tur context doluluğu (`0–100%`), 5s/7g limit göstergeleri ve faz başına canlı süre sayaçları.
- **8 Dilli Web UI:** Arayüzden anında İngilizce, Türkçe, Fransızca, Almanca, İsveççe, Rusça, Çince ve Hintçe seçimi.

## Hızlı Başlangıç

```powershell
uv sync
pnpm --dir web install
pnpm --dir web run build
uv tool install --force --editable .
cairensus
```

## Test & Derleme

```powershell
uv run --no-sync pytest -v
pnpm --dir web run build
```

## Lisans ve Atıf

Bu proje **[CC BY-NC 4.0](../../LICENSE)** lisansı altındadır: **ticari olmayan** araştırma, eğitim ve akademik amaçlarla kullanılabilir, değiştirilebilir ve paylaşılabilir; **Cairensus (`mberkanbicer`, `https://github.com/mberkanbicer/cairansus`) atfı zorunludur**. Ticari kullanım ayrı yazılı izin gerektirir.

Atıf için [`CITATION.cff`](../../CITATION.cff) dosyasını kullanabilirsiniz.
