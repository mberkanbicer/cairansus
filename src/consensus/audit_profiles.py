"""Prebuilt deep-audit task profiles in 8 supported UI & prompt languages."""

from __future__ import annotations

SUPPORTED_LANGS: tuple[str, ...] = ("en", "tr", "fr", "de", "sv", "ru", "zh", "hi")

AUDIT_PROFILES_BY_LANG: dict[str, list[dict[str, str]]] = {
    "tr": [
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
        {"id": "custom", "label": "Özel Görev", "description": "Kendi inceleme odağınızı serbestçe yazın.", "task": ""},
    ],
    "en": [
        {
            "id": "full_deep_audit",
            "label": "Full Deep Audit (Recommended)",
            "description": "Bugs, root cause, placeholder/mock code, incomplete implementations, gray areas, and improvements.",
            "task": (
                "Deeply audit the repository using only actual source code, tests, and runtime configs: "
                "(1) identify runtime and logic bugs with evidence and root_cause analysis, "
                "(2) catch leftover placeholder/mock/dummy/stub/hardcoded values and TODO/FIXME/NotImplemented remnants in production code, "
                "(3) detect incomplete, unwired, or incorrectly implemented features (incomplete_impl), "
                "(4) list ambiguous specs and uncovered edge cases (gray_area and open_questions), and "
                "(5) prioritize security, performance, architecture, and concrete improvement suggestions (improvement + suggested_fix)."
            ),
        },
        {
            "id": "placeholder_completeness",
            "label": "Placeholder / Mock / Incomplete",
            "description": "Fake data in production code, stubbed functions, unwired endpoints.",
            "task": (
                "Verify every placeholder, mock, dummy, stub, hardcoded fake value, silently swallowed error "
                "(empty catch/except pass), TODO/FIXME/NotImplemented marker, and unwired/incomplete implementation "
                "in production code with root cause and fix. Exclude intentional mocks inside test files."
            ),
        },
        {
            "id": "bug_root_cause",
            "label": "Bug & Root Cause (RCA)",
            "description": "Real defects, race conditions, data loss, invalid state transitions, and root causes.",
            "task": (
                "Find real bugs, race conditions, resource/connection leaks, missing error handling, edge-case failures, "
                "and incorrect assumptions. For each finding report the true root_cause, impact, and a verifiable suggested_fix."
            ),
        },
        {
            "id": "security_architecture",
            "label": "Security, Architecture & Gray Areas",
            "description": "Auth/input risks, dependency issues, ambiguous design decisions.",
            "task": (
                "Audit for security vulnerabilities (injection, path traversal, auth bypass, secret leak, unsafe defaults), "
                "architectural bottlenecks, and ambiguous design decisions (gray_area). Collect decisions needing human input in open_questions."
            ),
        },
        {"id": "custom", "label": "Custom Task", "description": "Write your own review focus freely.", "task": ""},
    ],
    "fr": [
        {
            "id": "full_deep_audit",
            "label": "Audit Complet (Recommandé)",
            "description": "Bugs, cause racine, placeholders/mocks, implémentations incomplètes, zones grises et améliorations.",
            "task": (
                "Auditez le projet uniquement à partir du code source, des tests et des configurations d'exécution : "
                "(1) bugs logiques/runtime avec preuve et root_cause, (2) placeholders/mocks/stubs/données factices et TODO/FIXME/NotImplemented en production, "
                "(3) fonctionnalités incomplètes ou mal câblées (incomplete_impl), (4) zones grises et cas limites (gray_area, open_questions), "
                "(5) recommandations sécurité, performance et architecture (improvement + suggested_fix)."
            ),
        },
        {
            "id": "placeholder_completeness",
            "label": "Placeholder / Mock / Incomplet",
            "description": "Données factices en production, fonctions inachevées, points d'entrée non reliés.",
            "task": (
                "Vérifiez chaque placeholder, mock, dummy, stub, valeur codée en dur, erreur avalée (except pass/catch vide), "
                "TODO/FIXME/NotImplemented et implémentation incomplète en production avec cause racine et correctif. Excluez les mocks intentionnels de test."
            ),
        },
        {
            "id": "bug_root_cause",
            "label": "Bugs & Cause Racine (RCA)",
            "description": "Vrais bugs, conditions de course, pertes de données et transitions d'état invalides.",
            "task": (
                "Trouvez les vrais bugs, race conditions, fuites de ressources, gestions d'erreurs manquantes et cas limites. "
                "Indiquez la cause racine réelle (root_cause), l'impact et un correctif vérifiable (suggested_fix)."
            ),
        },
        {
            "id": "security_architecture",
            "label": "Sécurité, Architecture & Zones Grises",
            "description": "Risques d'entrée/auth, dépendances, décisions d'architecture ambiguës.",
            "task": (
                "Auditez les failles de sécurité (injection, path traversal, auth bypass, fuite de secrets), les goulots architecturaux "
                "et les zones grises (gray_area). Rassemblez les questions nécessitant un arbitrage humain dans open_questions."
            ),
        },
        {"id": "custom", "label": "Tâche Personnalisée", "description": "Définissez librement votre objectif d'audit.", "task": ""},
    ],
    "de": [
        {
            "id": "full_deep_audit",
            "label": "Vollständiges Audit (Empfohlen)",
            "description": "Bugs, Ursachen, Platzhalter/Mocks, unvollständige Implementierungen, Grauzonen und Verbesserungen.",
            "task": (
                "Prüfen Sie das Repository ausschließlich anhand von Quellcode, Tests und Laufzeitkonfiguration: "
                "(1) Laufzeit- und Logikfehler mit Beleg und root_cause, (2) verbliebene Placeholder/Mocks/Stubs/Hardcoded-Werte und TODO/FIXME/NotImplemented im Produktionscode, "
                "(3) unvollständige oder falsch verdrahtete Funktionen (incomplete_impl), (4) unklare Spezifikationen und Randfälle (gray_area, open_questions), "
                "(5) Sicherheits-, Performance- und Architekturverbesserungen (improvement + suggested_fix)."
            ),
        },
        {
            "id": "placeholder_completeness",
            "label": "Placeholder / Mock / Unvollständig",
            "description": "Dummy-Daten im Produktionscode, Stub-Funktionen, unverdrahtete Endpunkte.",
            "task": (
                "Prüfen Sie jeden Placeholder, Mock, Dummy, Stub, hartcodierten Fake-Wert, stumm geschluckten Fehler, "
                "TODO/FIXME/NotImplemented und unvollständige Implementierungen im Produktionscode samt Ursache und Lösung. Test-Mocks ausschließen."
            ),
        },
        {
            "id": "bug_root_cause",
            "label": "Bugs & Ursachenanalyse (RCA)",
            "description": "Echte Fehler, Race Conditions, Datenverlust und fehlerhafte Zustandsübergänge.",
            "task": (
                "Finden Sie echte Bugs, Race Conditions, Ressourcenlecks, fehlende Fehlerbehandlung und Randfallfehler. "
                "Nennen Sie jeweils die echte Ursache (root_cause), Auswirkung und einen überprüfbaren Fix (suggested_fix)."
            ),
        },
        {
            "id": "security_architecture",
            "label": "Sicherheit, Architektur & Grauzonen",
            "description": "Auth-/Eingaberisiken, Abhängigkeiten, unklare Designentscheidungen.",
            "task": (
                "Prüfen Sie Sicherheitslücken (Injection, Path Traversal, Auth Bypass, Secret Leaks), Architekturengpässe "
                "und Grauzonen (gray_area). Sammeln Sie offene Entscheidungen für Menschen in open_questions."
            ),
        },
        {"id": "custom", "label": "Eigene Aufgabe", "description": "Formulieren Sie Ihren eigenen Prüfschwerpunkt.", "task": ""},
    ],
    "sv": [
        {
            "id": "full_deep_audit",
            "label": "Fullständig djupgranskning (Rekommenderas)",
            "description": "Buggar, grundorsaker, platshållare/mocks, ofullständig kod, gråzoner och förbättringar.",
            "task": (
                "Granska projektet på djupet utifrån verklig källkod, tester och konfiguration: "
                "(1) runtime- och logikbuggar med bevis och root_cause, (2) kvarvarande placeholder/mock/dummy/stub/hardkodade värden och TODO/FIXME/NotImplemented i produktionskod, "
                "(3) ofullständiga eller felkopplade funktioner (incomplete_impl), (4) otydliga specar och kantfall (gray_area, open_questions), "
                "(5) säkerhet, prestanda, arkitektur och konkreta förbättringar (improvement + suggested_fix)."
            ),
        },
        {
            "id": "placeholder_completeness",
            "label": "Placeholder / Mock / Ofullständig kod",
            "description": "Fejkdata i produktionskod, stubbade funktioner, okopplade endpoints.",
            "task": (
                "Verifiera varje placeholder, mock, dummy, stub, hårdkodat värde, tyst svalt fel, TODO/FIXME/NotImplemented "
                "och ofullständig implementation i produktionskod med grundorsak och lösning. Exkludera avsiktliga test-mocks."
            ),
        },
        {
            "id": "bug_root_cause",
            "label": "Buggar & grundorsak (RCA)",
            "description": "Verkliga fel, race conditions, dataförlust och ogiltiga tillstånd.",
            "task": (
                "Hitta verkliga buggar, race conditions, resursläckor, saknad felhantering och kantfall. "
                "Beskriv verklig root_cause, påverkan och verifierbar suggested_fix."
            ),
        },
        {
            "id": "security_architecture",
            "label": "Säkerhet, arkitektur & gråzoner",
            "description": "Auth-/indatarisker, beroenden och oklara designbeslut.",
            "task": (
                "Granska säkerhetsbrister (injection, path traversal, auth bypass, läckta hemligheter), arkitekturflaskhalsar "
                "och gråzoner (gray_area). Samla beslut som kräver mänsklig input i open_questions."
            ),
        },
        {"id": "custom", "label": "Anpassad uppgift", "description": "Skriv ditt eget granskningsfokus.", "task": ""},
    ],
    "ru": [
        {
            "id": "full_deep_audit",
            "label": "Полный глубокий аудит (Рекомендуется)",
            "description": "Баги, первопричины, заглушки/моки, неполные реализации, серые зоны и улучшения.",
            "task": (
                "Проведите глубокий аудит проекта исключительно по исходному коду, тестам и конфигурации: "
                "(1) ошибки логики и времени выполнения с доказательствами и root_cause, "
                "(2) оставшиеся placeholder/mock/dummy/stub/хардкод и TODO/FIXME/NotImplemented в прод-коде, "
                "(3) неполные или неподключённые функции (incomplete_impl), "
                "(4) неясные требования и граничные случаи (gray_area и open_questions), "
                "(5) улучшения безопасности, производительности и архитектуры (improvement + suggested_fix)."
            ),
        },
        {
            "id": "placeholder_completeness",
            "label": "Заглушки / Моки / Неполный код",
            "description": "Фейковые данные в продакшене, заглушки функций, неподключённые эндпоинты.",
            "task": (
                "Проверьте каждый placeholder, mock, dummy, stub, хардкод, подавленную ошибку, TODO/FIXME/NotImplemented "
                "и неполную реализацию в продакшен-коде с первопричиной и исправлением. Исключите намеренные моки в тестах."
            ),
        },
        {
            "id": "bug_root_cause",
            "label": "Баги и первопричины (RCA)",
            "description": "Реальные дефекты, гонки, потери данных и неверные переходы состояний.",
            "task": (
                "Найдите реальные баги, race conditions, утечки ресурсов, пробелы в обработке ошибок и граничные сбои. "
                "Для каждой находки укажите истинную root_cause, влияние и проверяемый suggested_fix."
            ),
        },
        {
            "id": "security_architecture",
            "label": "Безопасность, архитектура и серые зоны",
            "description": "Риски ввода/доступа, зависимости, неоднозначные архитектурные решения.",
            "task": (
                "Проверьте уязвимости безопасности (injection, path traversal, auth bypass, утечки секретов), "
                "архитектурные узкие места и серые зоны (gray_area). Соберите вопросы для человека в open_questions."
            ),
        },
        {"id": "custom", "label": "Своя задача", "description": "Опишите собственный фокус аудита.", "task": ""},
    ],
    "zh": [
        {
            "id": "full_deep_audit",
            "label": "全面深度审计（推荐）",
            "description": "缺陷、根因、占位/Mock、未完成实现、灰区与改进建议。",
            "task": (
                "仅基于真实源代码、测试和运行配置对项目进行深度审计："
                "(1) 结合证据和根因分析（root_cause）定位运行时与逻辑缺陷；"
                "(2) 找出生产代码中遗留的 placeholder/mock/dummy/stub/硬编码及 TODO/FIXME/NotImplemented；"
                "(3) 识别未完成、未接线或实现错误的功能（incomplete_impl）；"
                "(4) 列出需求模糊与边界未覆盖的灰区（gray_area 与 open_questions）；"
                "(5) 按优先级输出安全、性能、架构及具体改进建议（improvement + suggested_fix）。"
            ),
        },
        {
            "id": "placeholder_completeness",
            "label": "占位符 / Mock / 未完成代码",
            "description": "生产环境假数据、桩函数、未接线的接口。",
            "task": (
                "逐一核实生产代码中的所有 placeholder、mock、dummy、stub、硬编码假数据、静默吞错、"
                "TODO/FIXME/NotImplemented 及未完成实现（incomplete_impl），给出根因与修复方案，并排除测试文件中的合法 mock。"
            ),
        },
        {
            "id": "bug_root_cause",
            "label": "缺陷与根因分析（RCA）",
            "description": "真实缺陷、竞态条件、数据丢失与非法状态转换。",
            "task": (
                "查找真实 bug、竞态条件、资源泄漏、缺失错误处理及边界条件故障。"
                "为每项发现说明真正根因（root_cause）、影响范围及可验证修复方案（suggested_fix）。"
            ),
        },
        {
            "id": "security_architecture",
            "label": "安全、架构与灰区",
            "description": "鉴权/输入风险、依赖问题及不明确的设计决策。",
            "task": (
                "审计安全漏洞（注入、路径穿越、鉴权绕过、密钥泄漏、不安全默认值）、架构瓶颈及模糊设计（gray_area）。"
                "将需人工确认的关键决策汇总至 open_questions。"
            ),
        },
        {"id": "custom", "label": "自定义任务", "description": "自由填写您的审查重点。", "task": ""},
    ],
    "hi": [
        {
            "id": "full_deep_audit",
            "label": "पूर्ण गहन ऑडिट (अनुशंसित)",
            "description": "बग, मूल कारण, प्लेसहोल्डर/मॉक, अधूरे कार्यान्वयन, ग्रे-एरिया और सुधार सुझाव।",
            "task": (
                "केवल वास्तविक सोर्स कोड, टेस्ट और रनटाइम कॉन्फ़िगरेशन के आधार पर प्रोजेक्ट का गहन ऑडिट करें: "
                "(1) प्रमाण और root_cause के साथ रनटाइम व लॉजिक बग पहचानें, "
                "(2) प्रोडक्शन कोड में छूटे हुए placeholder/mock/dummy/stub/हार्डकोड मान और TODO/FIXME/NotImplemented खोजें, "
                "(3) अधूरे या गलत जुड़े फीचर (incomplete_impl) पहचानें, "
                "(4) अस्पष्ट विनिर्देश और एज-केस (gray_area और open_questions) सूचीबद्ध करें, "
                "(5) सुरक्षा, प्रदर्शन, आर्किटेक्चर और ठोस सुधार (improvement + suggested_fix) प्राथमिकता से रिपोर्ट करें।"
            ),
        },
        {
            "id": "placeholder_completeness",
            "label": "प्लेसहोल्डर / मॉक / अधूरा कोड",
            "description": "प्रोडक्शन में नकली डेटा, स्टब फ़ंक्शन, बिना जुड़े एंडपॉइंट।",
            "task": (
                "प्रोडक्शन कोड के हर placeholder, mock, dummy, stub, हार्डकोड नकली डेटा, चुपचाप निगली गई त्रुटि, "
                "TODO/FIXME/NotImplemented और अधूरे कार्यान्वयन को मूल कारण व समाधान सहित सत्यापित करें। टेस्ट फ़ाइलों के जानबूझकर बने मॉक बाहर रखें।"
            ),
        },
        {
            "id": "bug_root_cause",
            "label": "बग और मूल कारण (RCA)",
            "description": "वास्तविक दोष, रेस कंडीशन, डेटा हानि और गलत स्टेट ट्रांज़िशन।",
            "task": (
                "वास्तविक बग, रेस कंडीशन, रिसोर्स लीक, अधूरी एरर हैंडलिंग और एज-केस विफलताएँ खोजें। "
                "प्रत्येक निष्कर्ष में वास्तविक root_cause, प्रभाव और सत्यापन योग्य suggested_fix लिखें।"
            ),
        },
        {
            "id": "security_architecture",
            "label": "सुरक्षा, आर्किटेक्चर और ग्रे-एरिया",
            "description": "ऑथ/इनपुट जोखिम, निर्भरता मुद्दे और अस्पष्ट डिज़ाइन निर्णय।",
            "task": (
                "सुरक्षा कमजोरियों (injection, path traversal, auth bypass, secret leak, असुरक्षित डिफ़ॉल्ट), "
                "आर्किटेक्चर बाधाओं और ग्रे-एरिया (gray_area) की जाँच करें। मानवीय निर्णय वाले प्रश्न open_questions में लिखें।"
            ),
        },
        {"id": "custom", "label": "कस्टम कार्य", "description": "अपना समीक्षा फ़ोकस स्वतंत्र रूप से लिखें।", "task": ""},
    ],
}

AUDIT_PROFILES: list[dict[str, str]] = AUDIT_PROFILES_BY_LANG["tr"]


def get_audit_profiles(lang: str = "tr") -> list[dict[str, str]]:
    """Return deep-audit profiles localized to `lang` (falls back to English)."""
    code = (lang or "tr").strip().lower()
    if code in AUDIT_PROFILES_BY_LANG:
        return AUDIT_PROFILES_BY_LANG[code]
    return AUDIT_PROFILES_BY_LANG["en"]
