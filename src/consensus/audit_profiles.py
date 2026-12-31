"""Prebuilt Turkish deep-audit task profiles for inspecting external projects."""

from __future__ import annotations

AUDIT_PROFILES: list[dict[str, str]] = [
    {
        "id": "full_deep_audit",
        "label": "Tam Derin Denetim (Önerilen)",
        "description": "Bug, kök neden, placeholder/mock, eksik/hatalı implementasyon, gri alan ve iyileştirme önerileri.",
        "task": (
            "Projeyi yalnızca gerçek kaynak kod, testler ve çalışma zamanı yapılandırmalarına bakarak "
            "derinlemesine denetleyin: (1) Çalışma zamanı ve mantık bug'larını kanıt + kök neden analizi (root_cause) "
            "ile tespit edin, (2) Üretim kodunda unutulmuş placeholder/mock/dummy/stub/hardcoded değerleri ve "
            "TODO/FIXME/NotImplemented kalıntılarını ayıklayın, (3) Eksik, yarım kalmış, yanlış bağlanmış veya "
            "yanlış uygulanmış (incomplete_impl) özellikleri saptayın, (4) Belirsiz, çelişkili veya kenar durumları "
            "açık olmayan gri alanları (gray_area ve open_questions) listeleyin, (5) Güvenlik, performans, mimari "
            "ve somut iyileştirme önerilerini (improvement + suggested_fix) önceliklendirerek raporlayın."
        ),
    },
    {
        "id": "placeholder_completeness",
        "label": "Placeholder / Mock / Eksik Kod",
        "description": "Üretim kodundaki sahte veriler, yarım fonksiyonlar, bağlanmamış uç noktalar.",
        "task": (
            "Üretim kodundaki tüm placeholder, mock, dummy, stub, hardcoded/sahte veri, sessiz yutulan hata "
            "(empty catch/except pass), TODO/FIXME/NotImplemented izlerini ve yarım kalmış veya arayüz/API ile "
            "tam bağlanmamış (incomplete_impl) implementasyonları tek tek doğrulayıp kök nedenleri ve çözüm "
            "önerileriyle raporlayın. Test dosyalarındaki kasıtlı mock'ları yanlış pozitif olarak eleyin."
        ),
    },
    {
        "id": "bug_root_cause",
        "label": "Bug & Kök Neden (RCA)",
        "description": "Gerçek hatalar, race condition, veri kaybı, hatalı durum geçişleri ve kök nedenler.",
        "task": (
            "Koddaki gerçek bug'ları, yarış durumlarını (race condition), kaynak/bağlantı sızıntılarını, "
            "eksik hata yönetimlerini, sınır koşulu (edge case) hatalarını ve yanlış varsayımları bulun. "
            "Her bulgu için yüzeysel semptom yerine gerçek kök nedeni (root_cause), etki alanını ve "
            "doğrulanabilir düzeltme önerisini (suggested_fix) yazın."
        ),
    },
    {
        "id": "security_architecture",
        "label": "Güvenlik, Mimari & Gri Alan",
        "description": "Yetki/girdi riskleri, bağımlılık sorunları, belirsiz tasarım kararları.",
        "task": (
            "Projeyi güvenlik açıkları (injection, path traversal, auth bypass, secret leak, güvensiz varsayılanlar), "
            "mimari darboğazlar ve belirsiz/net olmayan tasarım kararları (gray_area) açısından denetleyin. "
            "Tüm kritik karar belirsizliklerini ve insan onayı gerektiren soruları open_questions altında toplayın."
        ),
    },
    {
        "id": "custom",
        "label": "Özel Görev",
        "description": "Kendi inceleme odağınızı serbestçe yazın.",
        "task": "",
    },
]
