<p align="center">
  <img src="./assets/readme/hero.svg" width="100%"
       alt="Cairensus — Local-first, read-only, neutral-codename multi-model audit, planning, and playbook engine">
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <img alt="React + Vite" src="https://img.shields.io/badge/ui-React%20%2B%20Vite-2d7a6c?style=flat-square">
  <img alt="SQLite WAL" src="https://img.shields.io/badge/db-SQLite%20WAL-b87324?style=flat-square">
  <img alt="Read-Only Isolation" src="https://img.shields.io/badge/mode-read--only-3d8b4f?style=flat-square">
</p>

**Cairensus**, yerel bilgisayarınızda çalışan, **salt-okunur** ve **nötr kod adlı** çoklu model araştırma, kod denetimi, çözüm planlama ve proje kiti (playbook & skill) orkestrasyon platformudur.

Birden fazla abonelik CLI'ını (`claude`, `codex`, `agy`), özel CLI araçlarını ve API anahtarlı modelleri (`openai_api`, `anthropic_api`, `gemini_api`) aynı proje klasörü üzerinde ortak bir **Blackboard** havuzunda buluşturur. Modeller birbirinin gerçek adını görmez; yalnızca nötr kod adlarıyla (`Atlas`, `Nova`, `Orion` veya kendi tanımladığınız üyeler) kanıta dayalı tartışarak oybirliğiyle nihai çıktı üretir.

---

<p align="center">
  <img src="./assets/readme/architecture.svg" width="100%"
       alt="Three-Phase Blackboard Consensus Pipeline: Local Repo feeds Deep Audit, Action Plan, and Project Playbook, each guarded by Blind R1, Cross-Critique, Revision, strict DISAGREE gate, and Unanimous Sign-Off">
</p>

## Neden Cairensus?

| Özellik | Ne Sağlar? |
| :--- | :--- |
| **Salt-Okunur & Taze Analiz** | Hedef proje klasörüne hiçbir dosya yazılmaz. `.md`/`.mdx`/`.planning/` ve log/veri dosyaları otomatik hariç tutulur; gerekirse ek izinli klasörler oturum başında açıkça tanımlanır. |
| **Nötr Kod Adları (Anti-Bias)** | Modeller birbirinin sağlayıcı/model adını asla görmez; Tur 1'de tamamen kör ve paralel çalışırlar. |
| **Sıkı Uzlaşı Kapısı & Eş Onayı** | Matriste gerçek `DISAGREE` varken otomatik senteze geçilmez (`deadlock_review`). Her faz çıktısı, yazman sentezinden sonra diğer aktif modellerin oybirliğini ve gerekirse revizyon döngüsünü gerektirir. |
| **Esnek Ekip & Oturum İçi Toggle** | İstediğiniz CLI'ı otomatik keşfedin veya API anahtarlı model ekleyin. Kotası dolan bir modeli **oturum ortasında** önceki faz çıktılarını kaybetmeden tek tıkla pasifleştirip kalan modellerle devam edin. |
| **Canlı Konsol, Kota & Telemetri** | Araç çağrıları, düşünme adımları, token toplamı, tek-tur context doluluğu (`0–100%`), 5s/7g limit göstergeleri ve faz başına/toplam canlı süre sayacı anlık izlenir. |
| **Aktivite-Tabanlı Timeout & Auto-Retry** | Claude kısmi mesaj akışı (`--include-partial-messages`), `600s` sessizlik / `1800s` üst sınır watchdog'u ve boş/bozuk JSON yanıtlarında 1× otomatik yeniden deneme tüm sağlayıcılarda ortaktır. |
| **Kopyala-Yapıştır Proje Kiti** | Faz 3 sonunda `TASK_LIST.md`, `CHECKLIST.md`, `TECH_STACK.md`, `WORKFLOWS.md`, `PROJECT_RULES.md` ve `.agents/skills/<slug>/SKILL.md` dosyaları tek tek kopyalanıp indirilebilir. |

---

## Hızlı Başlangıç

### Gereksinimler

- Python `3.12+` ve [`uv`](https://docs.astral.sh/uv/)
- Node.js `20+` ve `pnpm` (yalnızca Web UI'ı yeniden derlemek için)
- En az bir oturum açılmış CLI (`claude`, `codex`, `agy`, özel CLI) veya API anahtarı

### Kurulum & Çalıştırma

```powershell
# 1. Bağımlılıkları kurun
uv sync

# 2. Web UI üretim paketini derleyin
pnpm --dir web install
pnpm --dir web run build

# 3. Standalone CLI aracını global kurun (cairensus ve consensus komutları)
uv tool install --force --editable .

# 4. Uygulamayı başlatın
cairensus
```

### Kullanışlı Bayraklar

```powershell
cairensus --host 127.0.0.1 --port 8000 --no-browser
cairensus --db C:\yol\custom.db
```

---

## Yapılandırma & Ortam Değişkenleri

| Değişken | Varsayılan | Açıklama |
| :--- | :--- | :--- |
| `CONSENSUS_DB_PATH` | `%LOCALAPPDATA%\Consensus\consensus.db` | Kalıcı SQLite (WAL) veritabanı yolu |
| `CONSENSUS_TIMEOUT_SECONDS` | `1800` | Tekil model çağrısı için üst zaman aşımı (sn) |
| `CONSENSUS_IDLE_TIMEOUT_SECONDS` | `600` | Çıktı/aktivite kesilmesi zaman aşımı (sn) |

---

## 3 Aşamalı İş Akışı

1. **Faz 1 — Analiz (`analysis`):** Statik ön tarama (log/veri ve UI `placeholder=` öznitelikleri filtrelenmiş) → Kör Tur 1 → Çapraz Eleştiri Tur 2 → Savunma/Revizyon → Hibrit alternatif sentezi (gerekirse) → Oybirlikli `ConsensusReport`.
2. **Faz 2 — Planlama (`planning`):** Açık soru yanıtlarınız ve yönlendirici notlarınızla bağımsız plan önerileri → Çapraz plan eleştirisi → Revizyon → Oybirlikli `FinalImplementationPlan`.
3. **Faz 3 — Proje Kiti (`playbook`):** Görev listesi, kontrol listeleri, teknoloji yığını, iş akışları, kurallar ve projeye özgü `SKILL.md` taslakları tartışılıp onaylanır (`FinalProjectPlaybook`).

> Erken durdurulan turlarda **`Tur 2'den Devam Et`** akıllı algılaması ve önceki fazları koruyan **`Bu Fazı Baştan Başlat`** kontrolleri doğrudan sağ panelden erişilebilir.

---

## Güvenlik & Gizlilik

- `.env`, `*.db`, `*.sqlite*`, `.consensus/`, `*.pem`, `*.key`, `secrets/`, `credentials*` ve log dosyaları `.gitignore` ile sürüm kontrolünden hariç tutulmuştur.
- Uygulama içinde kaydedilen API anahtarları yalnızca yerel SQLite veritabanınızda saklanır; API yanıtlarında maskelenir ve loglara yazılmaz.
- Hedef proje dışındaki dizinlere erişim varsayılan olarak engellenir.

---

## Geliştirme & Test

```powershell
# Backend test paketi (80+ test)
uv run --no-sync pytest -v

# Frontend TypeScript + Vite derleme
pnpm --dir web run build
```

## Lisans

Bu depo **private** olarak yönetilmektedir. Tüm hakları saklıdır.
