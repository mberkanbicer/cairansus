"""Pure-Python 8-language Markdown renderers for Cairensus reports, plans, playbooks, and archives."""

from __future__ import annotations

from typing import Any

from consensus.schemas import (
    ConsensusReport,
    FinalImplementationPlan,
    FinalProjectPlaybook,
)

_LABELS: dict[str, dict[str, str]] = {
    "tr": {
        "report_title": "Ortak Analiz Raporu",
        "contributors": "Katkıda Bulunanlar",
        "exec_summary": "Yönetici Özeti",
        "agreed_findings": "Uzlaşılan Bulgular",
        "no_findings": "Uzlaşılan bulgu kaydedilmedi.",
        "agreed_by": "Onaylayanlar",
        "source_ids": "Kaynak Bulgu ID'leri",
        "description": "Açıklama",
        "impact": "Etki",
        "root_cause": "Kök Neden",
        "suggested_fix": "Önerilen Çözüm",
        "evidence": "Kanıtlar",
        "unresolved": "Çözülmemiş Görüş Ayrılıkları",
        "open_questions": "Açık Sorular",
        "plan_title": "Adım Adım Uygulama Planı",
        "approving_team": "Onaylayan Ekip",
        "summary": "Özet",
        "impl_steps": "Uygulama Adımları",
        "none": "Yok",
        "target_files": "Hedef Dosyalar",
        "dependencies": "Bağımlılıklar",
        "rationale": "Gerekçe",
        "exact_changes": "Değişiklik Detayı",
        "verification": "Doğrulama",
        "rollback": "Geri Alma (Rollback)",
        "risks": "Riskler ve Azaltma Stratejileri",
        "verif_checklist": "Doğrulama Kontrol Listesi",
        "overall_rollback": "Genel Geri Alma Planı",
        "playbook_title": "Proje Kiti (Task List, Checklist, Teknoloji, Kurallar & Skiller)",
        "task_list": "Görev Listesi",
        "acceptance_criteria": "Kabul Kriterleri",
        "checklists": "Kontrol Listeleri (Checklists)",
        "tech_stack": "Teknoloji & Araç Listesi",
        "col_tech": "Teknoloji",
        "col_cat": "Kategori",
        "col_purpose": "Amaç",
        "col_ver": "Kısıt / Sürüm",
        "col_rationale": "Gerekçe",
        "workflows": "Projeye Özgü İzlenmesi Gereken Yollar",
        "when_to_use": "Ne zaman kullanılır",
        "rules": "Uyulması Gereken Kurallar",
        "rule": "Kural",
        "enforcement": "Denetim / Uygulama",
        "recommended_skills": "Önerilen Projeye Özgü Skiller",
        "trigger_when": "Tetiklenme",
        "purpose": "Amaç",
        "key_instructions": "Temel Talimatlar",
        "phase_analysis": "Faz 1: Analiz",
        "phase_planning": "Faz 2: Planlama",
        "phase_playbook": "Faz 3: Proje Kiti",
        "phase1_short": "Faz 1 (Analiz)",
        "phase2_short": "Faz 2 (Planlama)",
        "phase3_short": "Faz 3 (Proje Kiti)",
        "round": "Tur",
        "error": "Hata",
        "unknown_error": "Bilinmeyen hata",
        "findings": "Bulgular",
        "updated_findings": "Güncellenmiş Bulgular",
        "new_findings": "Yeni Keşfedilen Bulgular",
        "plan_steps": "Plan Adımları",
        "updated_steps": "Güncellenmiş Plan Adımları",
        "missing_steps": "Eksik Adımlar",
        "critiques": "Çapraz Eleştiriler",
        "suggestion": "Öneri",
        "responses": "Savunma ve Yanıtlar",
        "ready_for_consensus": "Uzlaşıya hazır",
        "yes": "Evet",
        "no": "Hayır",
        "hybrid_resolutions": "Hibrit Alternatif Sentezleri",
        "recommended_tag": "Önerilen",
        "final_signoff": "Nihai Onay",
        "approved_yes": "✓ Onaylandı",
        "revision_req_badge": "↻ Revize İstendi",
        "revision_req_item": "Revize isteği",
        "confirmed_point": "Doğrulanan nokta",
        "tasks": "Görevler",
        "updated_tasks": "Güncellenmiş Görevler",
        "missing_tasks": "Eksik Görevler",
        "rules_short": "Kurallar",
        "updated_rules": "Güncellenmiş Kurallar",
        "missing_rules": "Eksik Kurallar",
        "skills_short": "Önerilen Skiller",
        "updated_skills": "Güncellenmiş Skiller",
        "missing_skills": "Eksik Skiller",
        "checklists_short": "Kontrol Listeleri",
        "updated_checklists": "Güncellenmiş Kontrol Listeleri",
        "items_unit": "madde",
        "tech_short": "Teknoloji Listesi",
        "updated_tech": "Güncellenmiş Teknoloji Listesi",
        "workflows_short": "İş Akışları",
        "updated_workflows": "Güncellenmiş İş Akışları",
        "when_short": "Ne zaman",
        "archive_title": "Cairensus Tam Oturum Arşivi",
        "session_id": "Oturum ID",
        "target_dir": "Hedef Klasör",
        "task": "Görev",
        "team_codenames": "Ekip (Kod Adları)",
        "status": "Durum",
        "telemetry_title": "Süre & Token Özeti",
        "total_duration": "Toplam Süre",
        "total_tokens": "Toplam Token",
        "entries_unit": "kayıt",
        "matrix_analysis": "Analiz Uzlaşı Matrisi",
        "matrix_planning": "Planlama Uzlaşı Matrisi",
        "matrix_playbook": "Proje Kiti Uzlaşı Matrisi",
        "consensus_word": "uzlaşı",
        "col_title": "Başlık",
        "timeline_title": "Kronolojik Tartışma Kaydı",
        "no_entries": "Henüz kayıt yok.",
        "human_note": "İnsan Yönlendirme Notu",
        "synthesis_note": "Sentez taslağı oluşturuldu.",
        "unit_s": "s",
        "unit_m": "dk",
        "unit_h": "sa",
    },
    "en": {
        "report_title": "Consensus Analysis Report",
        "contributors": "Contributors",
        "exec_summary": "Executive Summary",
        "agreed_findings": "Agreed Findings",
        "no_findings": "No agreed findings recorded.",
        "agreed_by": "Agreed By",
        "source_ids": "Source Finding IDs",
        "description": "Description",
        "impact": "Impact",
        "root_cause": "Root Cause",
        "suggested_fix": "Suggested Fix",
        "evidence": "Evidence",
        "unresolved": "Unresolved Disagreements",
        "open_questions": "Open Questions",
        "plan_title": "Step-by-Step Implementation Plan",
        "approving_team": "Approving Team",
        "summary": "Summary",
        "impl_steps": "Implementation Steps",
        "none": "None",
        "target_files": "Target Files",
        "dependencies": "Dependencies",
        "rationale": "Rationale",
        "exact_changes": "Exact Changes",
        "verification": "Verification",
        "rollback": "Rollback",
        "risks": "Risks and Mitigations",
        "verif_checklist": "Verification Checklist",
        "overall_rollback": "Overall Rollback Plan",
        "playbook_title": "Project Playbook (Tasks, Checklists, Tech Stack, Rules & Skills)",
        "task_list": "Task List",
        "acceptance_criteria": "Acceptance Criteria",
        "checklists": "Checklists",
        "tech_stack": "Technology & Tooling Stack",
        "col_tech": "Technology",
        "col_cat": "Category",
        "col_purpose": "Purpose",
        "col_ver": "Version / Constraint",
        "col_rationale": "Rationale",
        "workflows": "Project-Specific Workflows",
        "when_to_use": "When to use",
        "rules": "Mandatory Project Rules",
        "rule": "Rule",
        "enforcement": "Enforcement",
        "recommended_skills": "Recommended Project Skills",
        "trigger_when": "Trigger",
        "purpose": "Purpose",
        "key_instructions": "Key Instructions",
        "phase_analysis": "Phase 1: Analysis",
        "phase_planning": "Phase 2: Planning",
        "phase_playbook": "Phase 3: Project Kit",
        "phase1_short": "Phase 1 (Analysis)",
        "phase2_short": "Phase 2 (Planning)",
        "phase3_short": "Phase 3 (Project Kit)",
        "round": "Round",
        "error": "Error",
        "unknown_error": "Unknown error",
        "findings": "Findings",
        "updated_findings": "Updated Findings",
        "new_findings": "Newly Discovered Findings",
        "plan_steps": "Plan Steps",
        "updated_steps": "Updated Plan Steps",
        "missing_steps": "Missing Steps",
        "critiques": "Cross-Critiques",
        "suggestion": "Suggestion",
        "responses": "Defenses & Responses",
        "ready_for_consensus": "Ready for consensus",
        "yes": "Yes",
        "no": "No",
        "hybrid_resolutions": "Hybrid Alternative Syntheses",
        "recommended_tag": "Recommended",
        "final_signoff": "Final Sign-Off",
        "approved_yes": "✓ Approved",
        "revision_req_badge": "↻ Revision Requested",
        "revision_req_item": "Revision request",
        "confirmed_point": "Confirmed point",
        "tasks": "Tasks",
        "updated_tasks": "Updated Tasks",
        "missing_tasks": "Missing Tasks",
        "rules_short": "Rules",
        "updated_rules": "Updated Rules",
        "missing_rules": "Missing Rules",
        "skills_short": "Recommended Skills",
        "updated_skills": "Updated Skills",
        "missing_skills": "Missing Skills",
        "checklists_short": "Checklists",
        "updated_checklists": "Updated Checklists",
        "items_unit": "items",
        "tech_short": "Tech Stack",
        "updated_tech": "Updated Tech Stack",
        "workflows_short": "Workflows",
        "updated_workflows": "Updated Workflows",
        "when_short": "When",
        "archive_title": "Cairensus Full Session Archive",
        "session_id": "Session ID",
        "target_dir": "Target Directory",
        "task": "Task",
        "team_codenames": "Team (Codenames)",
        "status": "Status",
        "telemetry_title": "Duration & Token Summary",
        "total_duration": "Total Duration",
        "total_tokens": "Total Tokens",
        "entries_unit": "entries",
        "matrix_analysis": "Analysis Consensus Matrix",
        "matrix_planning": "Planning Consensus Matrix",
        "matrix_playbook": "Project Kit Consensus Matrix",
        "consensus_word": "agreed",
        "col_title": "Title",
        "timeline_title": "Chronological Discussion Log",
        "no_entries": "No entries yet.",
        "human_note": "Human Steering Note",
        "synthesis_note": "Synthesis draft produced.",
        "unit_s": "s",
        "unit_m": "m",
        "unit_h": "h",
    },
    "fr": {
        "report_title": "Rapport d'Analyse Consensuel",
        "contributors": "Contributeurs",
        "exec_summary": "Résumé Exécutif",
        "agreed_findings": "Constats Validés",
        "no_findings": "Aucun constat validé enregistré.",
        "agreed_by": "Approuvé par",
        "source_ids": "IDs sources",
        "description": "Description",
        "impact": "Impact",
        "root_cause": "Cause Racine",
        "suggested_fix": "Correctif Proposé",
        "evidence": "Preuves",
        "unresolved": "Désaccords Non Résolus",
        "open_questions": "Questions Ouvertes",
        "plan_title": "Plan d'Implémentation Étape par Étape",
        "approving_team": "Équipe Approbatrice",
        "summary": "Résumé",
        "impl_steps": "Étapes d'Implémentation",
        "none": "Aucune",
        "target_files": "Fichiers Cibles",
        "dependencies": "Dépendances",
        "rationale": "Justification",
        "exact_changes": "Modifications Exactes",
        "verification": "Vérification",
        "rollback": "Retour Arrière (Rollback)",
        "risks": "Risques et Atténuations",
        "verif_checklist": "Liste de Vérification",
        "overall_rollback": "Plan Global de Retour Arrière",
        "playbook_title": "Kit Projet (Tâches, Checklists, Tech, Règles & Compétences)",
        "task_list": "Liste des Tâches",
        "acceptance_criteria": "Critères d'Acceptation",
        "checklists": "Listes de Contrôle",
        "tech_stack": "Pile Technologique & Outils",
        "col_tech": "Technologie",
        "col_cat": "Catégorie",
        "col_purpose": "Usage",
        "col_ver": "Version / Contrainte",
        "col_rationale": "Justification",
        "workflows": "Flux de Travail Spécifiques",
        "when_to_use": "Quand l'utiliser",
        "rules": "Règles Obligatoires du Projet",
        "rule": "Règle",
        "enforcement": "Application / Contrôle",
        "recommended_skills": "Compétences Recommandées",
        "trigger_when": "Déclencheur",
        "purpose": "Objectif",
        "key_instructions": "Instructions Clés",
        "phase_analysis": "Phase 1 : Analyse",
        "phase_planning": "Phase 2 : Planification",
        "phase_playbook": "Phase 3 : Kit Projet",
        "phase1_short": "Phase 1 (Analyse)",
        "phase2_short": "Phase 2 (Planification)",
        "phase3_short": "Phase 3 (Kit Projet)",
        "round": "Tour",
        "error": "Erreur",
        "unknown_error": "Erreur inconnue",
        "findings": "Constats",
        "updated_findings": "Constats Mis à Jour",
        "new_findings": "Nouveaux Constats",
        "plan_steps": "Étapes du Plan",
        "updated_steps": "Étapes Mises à Jour",
        "missing_steps": "Étapes Manquantes",
        "critiques": "Critiques Croisées",
        "suggestion": "Suggestion",
        "responses": "Défenses & Réponses",
        "ready_for_consensus": "Prêt pour consensus",
        "yes": "Oui",
        "no": "Non",
        "hybrid_resolutions": "Synthèses Hybrides",
        "recommended_tag": "Recommandé",
        "final_signoff": "Approbation Finale",
        "approved_yes": "✓ Approuvé",
        "revision_req_badge": "↻ Révision Demandée",
        "revision_req_item": "Demande de révision",
        "confirmed_point": "Point confirmé",
        "tasks": "Tâches",
        "updated_tasks": "Tâches Mises à Jour",
        "missing_tasks": "Tâches Manquantes",
        "rules_short": "Règles",
        "updated_rules": "Règles Mises à Jour",
        "missing_rules": "Règles Manquantes",
        "skills_short": "Compétences",
        "updated_skills": "Compétences Mises à Jour",
        "missing_skills": "Compétences Manquantes",
        "checklists_short": "Checklists",
        "updated_checklists": "Checklists Mises à Jour",
        "items_unit": "éléments",
        "tech_short": "Technologies",
        "updated_tech": "Technologies Mises à Jour",
        "workflows_short": "Flux de Travail",
        "updated_workflows": "Flux Mis à Jour",
        "when_short": "Quand",
        "archive_title": "Archive Complète de Session Cairensus",
        "session_id": "ID de Session",
        "target_dir": "Dossier Cible",
        "task": "Tâche",
        "team_codenames": "Équipe (Noms de Code)",
        "status": "Statut",
        "telemetry_title": "Résumé Durée & Jetons",
        "total_duration": "Durée Totale",
        "total_tokens": "Total Jetons",
        "entries_unit": "entrées",
        "matrix_analysis": "Matrice de Consensus — Analyse",
        "matrix_planning": "Matrice de Consensus — Planification",
        "matrix_playbook": "Matrice de Consensus — Kit Projet",
        "consensus_word": "validés",
        "col_title": "Titre",
        "timeline_title": "Journal Chronologique",
        "no_entries": "Aucune entrée.",
        "human_note": "Note d'Orientation Humaine",
        "synthesis_note": "Brouillon de synthèse généré.",
        "unit_s": "s",
        "unit_m": "min",
        "unit_h": "h",
    },
    "de": {
        "report_title": "Konsens-Analysebericht",
        "contributors": "Mitwirkende",
        "exec_summary": "Zusammenfassung",
        "agreed_findings": "Abgestimmte Befunde",
        "no_findings": "Keine abgestimmten Befunde erfasst.",
        "agreed_by": "Bestätigt von",
        "source_ids": "Quell-Befund-IDs",
        "description": "Beschreibung",
        "impact": "Auswirkung",
        "root_cause": "Ursache",
        "suggested_fix": "Lösungsvorschlag",
        "evidence": "Belege",
        "unresolved": "Offene Meinungsverschiedenheiten",
        "open_questions": "Offene Fragen",
        "plan_title": "Schritt-für-Schritt-Umsetzungsplan",
        "approving_team": "Freigebendes Team",
        "summary": "Überblick",
        "impl_steps": "Umsetzungsschritte",
        "none": "Keine",
        "target_files": "Zieldateien",
        "dependencies": "Abhängigkeiten",
        "rationale": "Begründung",
        "exact_changes": "Konkrete Änderungen",
        "verification": "Verifizierung",
        "rollback": "Rollback",
        "risks": "Risiken & Gegenmaßnahmen",
        "verif_checklist": "Verifizierungs-Checkliste",
        "overall_rollback": "Gesamt-Rollback-Plan",
        "playbook_title": "Projekt-Kit (Aufgaben, Checklisten, Tech-Stack, Regeln & Skills)",
        "task_list": "Aufgabenliste",
        "acceptance_criteria": "Akzeptanzkriterien",
        "checklists": "Checklisten",
        "tech_stack": "Technologie- & Tool-Liste",
        "col_tech": "Technologie",
        "col_cat": "Kategorie",
        "col_purpose": "Zweck",
        "col_ver": "Version / Einschränkung",
        "col_rationale": "Begründung",
        "workflows": "Projektspezifische Workflows",
        "when_to_use": "Wann anwenden",
        "rules": "Verbindliche Projektregeln",
        "rule": "Regel",
        "enforcement": "Durchsetzung",
        "recommended_skills": "Empfohlene Projekt-Skills",
        "trigger_when": "Auslöser",
        "purpose": "Zweck",
        "key_instructions": "Kernanweisungen",
        "phase_analysis": "Phase 1: Analyse",
        "phase_planning": "Phase 2: Planung",
        "phase_playbook": "Phase 3: Projekt-Kit",
        "phase1_short": "Phase 1 (Analyse)",
        "phase2_short": "Phase 2 (Planung)",
        "phase3_short": "Phase 3 (Projekt-Kit)",
        "round": "Runde",
        "error": "Fehler",
        "unknown_error": "Unbekannter Fehler",
        "findings": "Befunde",
        "updated_findings": "Aktualisierte Befunde",
        "new_findings": "Neu entdeckte Befunde",
        "plan_steps": "Planschritte",
        "updated_steps": "Aktualisierte Planschritte",
        "missing_steps": "Fehlende Schritte",
        "critiques": "Querkritiken",
        "suggestion": "Vorschlag",
        "responses": "Antworten & Verteidigungen",
        "ready_for_consensus": "Bereit für Konsens",
        "yes": "Ja",
        "no": "Nein",
        "hybrid_resolutions": "Hybride Alternativen",
        "recommended_tag": "Empfohlen",
        "final_signoff": "Endfreigabe",
        "approved_yes": "✓ Freigegeben",
        "revision_req_badge": "↻ Überarbeitung angefordert",
        "revision_req_item": "Änderungswunsch",
        "confirmed_point": "Bestätigter Punkt",
        "tasks": "Aufgaben",
        "updated_tasks": "Aktualisierte Aufgaben",
        "missing_tasks": "Fehlende Aufgaben",
        "rules_short": "Regeln",
        "updated_rules": "Aktualisierte Regeln",
        "missing_rules": "Fehlende Regeln",
        "skills_short": "Empfohlene Skills",
        "updated_skills": "Aktualisierte Skills",
        "missing_skills": "Fehlende Skills",
        "checklists_short": "Checklisten",
        "updated_checklists": "Aktualisierte Checklisten",
        "items_unit": "Punkte",
        "tech_short": "Tech-Stack",
        "updated_tech": "Aktualisierter Tech-Stack",
        "workflows_short": "Workflows",
        "updated_workflows": "Aktualisierte Workflows",
        "when_short": "Wann",
        "archive_title": "Cairensus Vollständiges Sitzungsarchiv",
        "session_id": "Sitzungs-ID",
        "target_dir": "Zielordner",
        "task": "Aufgabe",
        "team_codenames": "Team (Codenamen)",
        "status": "Status",
        "telemetry_title": "Dauer- & Token-Übersicht",
        "total_duration": "Gesamtdauer",
        "total_tokens": "Gesamt-Tokens",
        "entries_unit": "Einträge",
        "matrix_analysis": "Analyse-Konsensmatrix",
        "matrix_planning": "Planungs-Konsensmatrix",
        "matrix_playbook": "Projekt-Kit-Konsensmatrix",
        "consensus_word": "einig",
        "col_title": "Titel",
        "timeline_title": "Chronologisches Protokoll",
        "no_entries": "Noch keine Einträge.",
        "human_note": "Steuerungshinweis (Mensch)",
        "synthesis_note": "Synthese-Entwurf erstellt.",
        "unit_s": "s",
        "unit_m": "m",
        "unit_h": "h",
    },
    "sv": {
        "report_title": "Gemensam Analysrapport",
        "contributors": "Bidragsgivare",
        "exec_summary": "Sammanfattning",
        "agreed_findings": "Överenskomna Fynd",
        "no_findings": "Inga överenskomna fynd registrerade.",
        "agreed_by": "Godkänd av",
        "source_ids": "Käll-ID:n",
        "description": "Beskrivning",
        "impact": "Påverkan",
        "root_cause": "Grundorsak",
        "suggested_fix": "Föreslagen Lösning",
        "evidence": "Bevis",
        "unresolved": "Olösta Oenigheter",
        "open_questions": "Öppna Frågor",
        "plan_title": "Steg-för-steg Implementationsplan",
        "approving_team": "Godkännande Team",
        "summary": "Översikt",
        "impl_steps": "Implementationssteg",
        "none": "Inga",
        "target_files": "Målfiler",
        "dependencies": "Beroenden",
        "rationale": "Motivering",
        "exact_changes": "Exakta Ändringar",
        "verification": "Verifiering",
        "rollback": "Återställning (Rollback)",
        "risks": "Risker och Åtgärder",
        "verif_checklist": "Verifieringschecklista",
        "overall_rollback": "Övergripande Återställningsplan",
        "playbook_title": "Projektkit (Uppgifter, Checklistor, Teknik, Regler & Skills)",
        "task_list": "Uppgiftslista",
        "acceptance_criteria": "Acceptanskriterier",
        "checklists": "Checklistor",
        "tech_stack": "Teknik- & Verktygslista",
        "col_tech": "Teknik",
        "col_cat": "Kategori",
        "col_purpose": "Syfte",
        "col_ver": "Version / Begränsning",
        "col_rationale": "Motivering",
        "workflows": "Projektspecifika Arbetsflöden",
        "when_to_use": "När det används",
        "rules": "Obligatoriska Projektregler",
        "rule": "Regel",
        "enforcement": "Efterlevnad",
        "recommended_skills": "Rekommenderade Projekt-Skills",
        "trigger_when": "Utlösare",
        "purpose": "Syfte",
        "key_instructions": "Nyckelinstruktioner",
        "phase_analysis": "Fas 1: Analys",
        "phase_planning": "Fas 2: Planering",
        "phase_playbook": "Fas 3: Projektkit",
        "phase1_short": "Fas 1 (Analys)",
        "phase2_short": "Fas 2 (Planering)",
        "phase3_short": "Fas 3 (Projektkit)",
        "round": "Runda",
        "error": "Fel",
        "unknown_error": "Okänt fel",
        "findings": "Fynd",
        "updated_findings": "Uppdaterade Fynd",
        "new_findings": "Nya Fynd",
        "plan_steps": "Plansteg",
        "updated_steps": "Uppdaterade Plansteg",
        "missing_steps": "Saknade Steg",
        "critiques": "Korsgranskningar",
        "suggestion": "Förslag",
        "responses": "Svar & Försvar",
        "ready_for_consensus": "Redo för konsensus",
        "yes": "Ja",
        "no": "Nej",
        "hybrid_resolutions": "Hybridalternativ",
        "recommended_tag": "Rekommenderad",
        "final_signoff": "Slutgodkännande",
        "approved_yes": "✓ Godkänd",
        "revision_req_badge": "↻ Ändring begärd",
        "revision_req_item": "Ändringsbegäran",
        "confirmed_point": "Bekräftad punkt",
        "tasks": "Uppgifter",
        "updated_tasks": "Uppdaterade Uppgifter",
        "missing_tasks": "Saknade Uppgifter",
        "rules_short": "Regler",
        "updated_rules": "Uppdaterade Regler",
        "missing_rules": "Saknade Regler",
        "skills_short": "Rekommenderade Skills",
        "updated_skills": "Uppdaterade Skills",
        "missing_skills": "Saknade Skills",
        "checklists_short": "Checklistor",
        "updated_checklists": "Uppdaterade Checklistor",
        "items_unit": "punkter",
        "tech_short": "Tekniklista",
        "updated_tech": "Uppdaterad Tekniklista",
        "workflows_short": "Arbetsflöden",
        "updated_workflows": "Uppdaterade Arbetsflöden",
        "when_short": "När",
        "archive_title": "Cairensus Fullständigt Sessionsarkiv",
        "session_id": "Sessions-ID",
        "target_dir": "Målmapp",
        "task": "Uppgift",
        "team_codenames": "Team (Kodnamn)",
        "status": "Status",
        "telemetry_title": "Tid- & Tokenöversikt",
        "total_duration": "Total Tid",
        "total_tokens": "Totalt Tokens",
        "entries_unit": "poster",
        "matrix_analysis": "Konsensusmatris — Analys",
        "matrix_planning": "Konsensusmatris — Planering",
        "matrix_playbook": "Konsensusmatris — Projektkit",
        "consensus_word": "överens",
        "col_title": "Titel",
        "timeline_title": "Kronologisk Diskussionslogg",
        "no_entries": "Inga poster ännu.",
        "human_note": "Mänsklig Styrningsnotering",
        "synthesis_note": "Syntesutkast skapat.",
        "unit_s": "s",
        "unit_m": "m",
        "unit_h": "h",
    },
    "ru": {
        "report_title": "Совместный аналитический отчёт",
        "contributors": "Участники",
        "exec_summary": "Краткое резюме",
        "agreed_findings": "Согласованные находки",
        "no_findings": "Согласованные находки не зафиксированы.",
        "agreed_by": "Подтвердили",
        "source_ids": "Исходные ID",
        "description": "Описание",
        "impact": "Влияние",
        "root_cause": "Первопричина",
        "suggested_fix": "Предлагаемое исправление",
        "evidence": "Доказательства",
        "unresolved": "Нерешённые разногласия",
        "open_questions": "Открытые вопросы",
        "plan_title": "Пошаговый план реализации",
        "approving_team": "Утвердившая команда",
        "summary": "Сводка",
        "impl_steps": "Шаги реализации",
        "none": "Нет",
        "target_files": "Целевые файлы",
        "dependencies": "Зависимости",
        "rationale": "Обоснование",
        "exact_changes": "Точные изменения",
        "verification": "Проверка",
        "rollback": "Откат (Rollback)",
        "risks": "Риски и меры снижения",
        "verif_checklist": "Чек-лист проверки",
        "overall_rollback": "Общий план отката",
        "playbook_title": "Набор проекта (Задачи, Чек-листы, Стек, Правила и Навыки)",
        "task_list": "Список задач",
        "acceptance_criteria": "Критерии приёмки",
        "checklists": "Чек-листы",
        "tech_stack": "Стек технологий и инструментов",
        "col_tech": "Технология",
        "col_cat": "Категория",
        "col_purpose": "Назначение",
        "col_ver": "Версия / Ограничение",
        "col_rationale": "Обоснование",
        "workflows": "Рабочие процессы проекта",
        "when_to_use": "Когда использовать",
        "rules": "Обязательные правила проекта",
        "rule": "Правило",
        "enforcement": "Контроль соблюдения",
        "recommended_skills": "Рекомендуемые навыки",
        "trigger_when": "Триггер",
        "purpose": "Цель",
        "key_instructions": "Ключевые инструкции",
        "phase_analysis": "Фаза 1: Анализ",
        "phase_planning": "Фаза 2: Планирование",
        "phase_playbook": "Фаза 3: Набор проекта",
        "phase1_short": "Фаза 1 (Анализ)",
        "phase2_short": "Фаза 2 (Планирование)",
        "phase3_short": "Фаза 3 (Набор проекта)",
        "round": "Раунд",
        "error": "Ошибка",
        "unknown_error": "Неизвестная ошибка",
        "findings": "Находки",
        "updated_findings": "Обновлённые находки",
        "new_findings": "Новые находки",
        "plan_steps": "Шаги плана",
        "updated_steps": "Обновлённые шаги",
        "missing_steps": "Недостающие шаги",
        "critiques": "Перекрёстная критика",
        "suggestion": "Предложение",
        "responses": "Ответы и аргументы",
        "ready_for_consensus": "Готов к консенсусу",
        "yes": "Да",
        "no": "Нет",
        "hybrid_resolutions": "Гибридные альтернативы",
        "recommended_tag": "Рекомендуется",
        "final_signoff": "Финальное утверждение",
        "approved_yes": "✓ Утверждено",
        "revision_req_badge": "↻ Требуется доработка",
        "revision_req_item": "Запрос на доработку",
        "confirmed_point": "Подтверждённый пункт",
        "tasks": "Задачи",
        "updated_tasks": "Обновлённые задачи",
        "missing_tasks": "Недостающие задачи",
        "rules_short": "Правила",
        "updated_rules": "Обновлённые правила",
        "missing_rules": "Недостающие правила",
        "skills_short": "Навыки",
        "updated_skills": "Обновлённые навыки",
        "missing_skills": "Недостающие навыки",
        "checklists_short": "Чек-листы",
        "updated_checklists": "Обновлённые чек-листы",
        "items_unit": "пунктов",
        "tech_short": "Стек технологий",
        "updated_tech": "Обновлённый стек",
        "workflows_short": "Процессы",
        "updated_workflows": "Обновлённые процессы",
        "when_short": "Когда",
        "archive_title": "Полный архив сессии Cairensus",
        "session_id": "ID сессии",
        "target_dir": "Целевой каталог",
        "task": "Задача",
        "team_codenames": "Команда (псевдонимы)",
        "status": "Статус",
        "telemetry_title": "Сводка времени и токенов",
        "total_duration": "Общее время",
        "total_tokens": "Всего токенов",
        "entries_unit": "записей",
        "matrix_analysis": "Матрица консенсуса — Анализ",
        "matrix_planning": "Матрица консенсуса — Планирование",
        "matrix_playbook": "Матрица консенсуса — Набор проекта",
        "consensus_word": "согласовано",
        "col_title": "Название",
        "timeline_title": "Хронологический журнал обсуждения",
        "no_entries": "Записей пока нет.",
        "human_note": "Заметка человека",
        "synthesis_note": "Черновик синтеза сформирован.",
        "unit_s": "с",
        "unit_m": "м",
        "unit_h": "ч",
    },
    "zh": {
        "report_title": "共识分析报告",
        "contributors": "贡献成员",
        "exec_summary": "执行摘要",
        "agreed_findings": "已达成共识的发现",
        "no_findings": "暂无已达成共识的发现。",
        "agreed_by": "确认成员",
        "source_ids": "来源发现 ID",
        "description": "描述",
        "impact": "影响",
        "root_cause": "根本原因",
        "suggested_fix": "建议修复",
        "evidence": "代码证据",
        "unresolved": "未解决的分歧",
        "open_questions": "待确认问题",
        "plan_title": "分步实施计划",
        "approving_team": "批准团队",
        "summary": "概述",
        "impl_steps": "实施步骤",
        "none": "无",
        "target_files": "目标文件",
        "dependencies": "依赖项",
        "rationale": "理由",
        "exact_changes": "具体变更",
        "verification": "验证方式",
        "rollback": "回滚说明",
        "risks": "风险与缓解措施",
        "verif_checklist": "验证检查清单",
        "overall_rollback": "总体回滚计划",
        "playbook_title": "项目套件（任务、清单、技术栈、规范与技能）",
        "task_list": "任务列表",
        "acceptance_criteria": "验收标准",
        "checklists": "检查清单",
        "tech_stack": "技术与工具清单",
        "col_tech": "技术",
        "col_cat": "类别",
        "col_purpose": "用途",
        "col_ver": "版本 / 约束",
        "col_rationale": "理由",
        "workflows": "项目专属工作流",
        "when_to_use": "适用场景",
        "rules": "必须遵守的项目规范",
        "rule": "规范",
        "enforcement": "执行与检查",
        "recommended_skills": "推荐项目技能",
        "trigger_when": "触发条件",
        "purpose": "目的",
        "key_instructions": "核心指令",
        "phase_analysis": "阶段 1：分析",
        "phase_planning": "阶段 2：规划",
        "phase_playbook": "阶段 3：项目套件",
        "phase1_short": "阶段 1（分析）",
        "phase2_short": "阶段 2（规划）",
        "phase3_short": "阶段 3（项目套件）",
        "round": "轮次",
        "error": "错误",
        "unknown_error": "未知错误",
        "findings": "发现",
        "updated_findings": "更新后的发现",
        "new_findings": "新发现",
        "plan_steps": "计划步骤",
        "updated_steps": "更新后的步骤",
        "missing_steps": "缺失步骤",
        "critiques": "交叉评审",
        "suggestion": "建议",
        "responses": "回应与辩护",
        "ready_for_consensus": "已准备好达成共识",
        "yes": "是",
        "no": "否",
        "hybrid_resolutions": "混合替代方案",
        "recommended_tag": "推荐",
        "final_signoff": "最终签核",
        "approved_yes": "✓ 已批准",
        "revision_req_badge": "↻ 要求修订",
        "revision_req_item": "修订要求",
        "confirmed_point": "已确认要点",
        "tasks": "任务",
        "updated_tasks": "更新后的任务",
        "missing_tasks": "缺失任务",
        "rules_short": "规范",
        "updated_rules": "更新后的规范",
        "missing_rules": "缺失规范",
        "skills_short": "推荐技能",
        "updated_skills": "更新后的技能",
        "missing_skills": "缺失技能",
        "checklists_short": "检查清单",
        "updated_checklists": "更新后的清单",
        "items_unit": "项",
        "tech_short": "技术清单",
        "updated_tech": "更新后的技术清单",
        "workflows_short": "工作流",
        "updated_workflows": "更新后的工作流",
        "when_short": "场景",
        "archive_title": "Cairensus 完整会话归档",
        "session_id": "会话 ID",
        "target_dir": "目标目录",
        "task": "任务",
        "team_codenames": "团队（代号）",
        "status": "状态",
        "telemetry_title": "耗时与 Token 汇总",
        "total_duration": "总耗时",
        "total_tokens": "总 Token 数",
        "entries_unit": "条记录",
        "matrix_analysis": "分析共识矩阵",
        "matrix_planning": "规划共识矩阵",
        "matrix_playbook": "项目套件共识矩阵",
        "consensus_word": "已共识",
        "col_title": "标题",
        "timeline_title": "按时间顺序的讨论记录",
        "no_entries": "暂无记录。",
        "human_note": "人工引导备注",
        "synthesis_note": "已生成综合草稿。",
        "unit_s": "秒",
        "unit_m": "分",
        "unit_h": "时",
    },
    "hi": {
        "report_title": "संयुक्त विश्लेषण रिपोर्ट",
        "contributors": "योगदानकर्ता",
        "exec_summary": "कार्यकारी सारांश",
        "agreed_findings": "सहमत निष्कर्ष",
        "no_findings": "कोई सहमत निष्कर्ष दर्ज नहीं है।",
        "agreed_by": "स्वीकृतकर्ता",
        "source_ids": "स्रोत निष्कर्ष ID",
        "description": "विवरण",
        "impact": "प्रभाव",
        "root_cause": "मूल कारण",
        "suggested_fix": "सुझाया गया समाधान",
        "evidence": "प्रमाण",
        "unresolved": "अनसुलझे मतभेद",
        "open_questions": "खुले प्रश्न",
        "plan_title": "चरण-दर-चरण कार्यान्वयन योजना",
        "approving_team": "अनुमोदक टीम",
        "summary": "सारांश",
        "impl_steps": "कार्यान्वयन चरण",
        "none": "कोई नहीं",
        "target_files": "लक्ष्य फ़ाइलें",
        "dependencies": "निर्भरताएँ",
        "rationale": "तर्क",
        "exact_changes": "सटीक परिवर्तन",
        "verification": "सत्यापन",
        "rollback": "रोलबैक",
        "risks": "जोखिम और शमन रणनीतियाँ",
        "verif_checklist": "सत्यापन चेकलिस्ट",
        "overall_rollback": "समग्र रोलबैक योजना",
        "playbook_title": "प्रोजेक्ट किट (टास्क, चेकलिस्ट, टेक स्टैक, नियम व स्किल्स)",
        "task_list": "कार्य सूची",
        "acceptance_criteria": "स्वीकृति मानदंड",
        "checklists": "चेकलिस्ट",
        "tech_stack": "तकनीक और टूल सूची",
        "col_tech": "तकनीक",
        "col_cat": "श्रेणी",
        "col_purpose": "उद्देश्य",
        "col_ver": "संस्करण / सीमा",
        "col_rationale": "तर्क",
        "workflows": "प्रोजेक्ट-विशिष्ट वर्कफ़्लो",
        "when_to_use": "कब उपयोग करें",
        "rules": "अनिवार्य प्रोजेक्ट नियम",
        "rule": "नियम",
        "enforcement": "प्रवर्तन",
        "recommended_skills": "अनुशंसित प्रोजेक्ट स्किल्स",
        "trigger_when": "ट्रिगर",
        "purpose": "उद्देश्य",
        "key_instructions": "मुख्य निर्देश",
        "phase_analysis": "चरण 1: विश्लेषण",
        "phase_planning": "चरण 2: योजना",
        "phase_playbook": "चरण 3: प्रोजेक्ट किट",
        "phase1_short": "चरण 1 (विश्लेषण)",
        "phase2_short": "चरण 2 (योजना)",
        "phase3_short": "चरण 3 (प्रोजेक्ट किट)",
        "round": "राउंड",
        "error": "त्रुटि",
        "unknown_error": "अज्ञात त्रुटि",
        "findings": "निष्कर्ष",
        "updated_findings": "अद्यतन निष्कर्ष",
        "new_findings": "नए निष्कर्ष",
        "plan_steps": "योजना चरण",
        "updated_steps": "अद्यतन योजना चरण",
        "missing_steps": "छूटे हुए चरण",
        "critiques": "क्रॉस-समीक्षा",
        "suggestion": "सुझाव",
        "responses": "उत्तर और बचाव",
        "ready_for_consensus": "सहमति के लिए तैयार",
        "yes": "हाँ",
        "no": "नहीं",
        "hybrid_resolutions": "हाइब्रिड विकल्प संश्लेषण",
        "recommended_tag": "अनुशंसित",
        "final_signoff": "अंतिम स्वीकृति",
        "approved_yes": "✓ स्वीकृत",
        "revision_req_badge": "↻ संशोधन अनुरोधित",
        "revision_req_item": "संशोधन अनुरोध",
        "confirmed_point": "पुष्ट बिंदु",
        "tasks": "कार्य",
        "updated_tasks": "अद्यतन कार्य",
        "missing_tasks": "छूटे हुए कार्य",
        "rules_short": "नियम",
        "updated_rules": "अद्यतन नियम",
        "missing_rules": "छूटे हुए नियम",
        "skills_short": "अनुशंसित स्किल्स",
        "updated_skills": "अद्यतन स्किल्स",
        "missing_skills": "छूटे हुए स्किल्स",
        "checklists_short": "चेकलिस्ट",
        "updated_checklists": "अद्यतन चेकलिस्ट",
        "items_unit": "आइटम",
        "tech_short": "तकनीक सूची",
        "updated_tech": "अद्यतन तकनीक सूची",
        "workflows_short": "वर्कफ़्लो",
        "updated_workflows": "अद्यतन वर्कफ़्लो",
        "when_short": "कब",
        "archive_title": "Cairensus पूर्ण सत्र अभिलेख",
        "session_id": "सत्र ID",
        "target_dir": "लक्ष्य फ़ोल्डर",
        "task": "कार्य",
        "team_codenames": "टीम (कोडनाम)",
        "status": "स्थिति",
        "telemetry_title": "अवधि और टोकन सारांश",
        "total_duration": "कुल अवधि",
        "total_tokens": "कुल टोकन",
        "entries_unit": "प्रविष्टियाँ",
        "matrix_analysis": "विश्लेषण सहमति मैट्रिक्स",
        "matrix_planning": "योजना सहमति मैट्रिक्स",
        "matrix_playbook": "प्रोजेक्ट किट सहमति मैट्रिक्स",
        "consensus_word": "सहमत",
        "col_title": "शीर्षक",
        "timeline_title": "कालानुक्रमिक चर्चा लॉग",
        "no_entries": "अभी कोई प्रविष्टि नहीं।",
        "human_note": "मानव मार्गदर्शन नोट",
        "synthesis_note": "संश्लेषण ड्राफ्ट तैयार किया गया।",
        "unit_s": "से",
        "unit_m": "मि",
        "unit_h": "घं",
    },
}


def _lbl(language: str | None) -> dict[str, str]:
    code = (language or "tr").strip().lower()
    return _LABELS.get(code, _LABELS["en"])


def _format_duration(seconds: float, language: str = "tr") -> str:
    L = _lbl(language)
    secs = max(0, int(round(seconds)))
    if secs < 60:
        return f"{secs}{L['unit_s']}"
    mins, rem = divmod(secs, 60)
    if mins < 60:
        return f"{mins}{L['unit_m']} {rem:02d}{L['unit_s']}"
    hours, rem_mins = divmod(mins, 60)
    return f"{hours}{L['unit_h']} {rem_mins:02d}{L['unit_m']}"


def render_report_markdown(report: ConsensusReport, language: str = "tr") -> str:
    """Render a ConsensusReport as clean, shareable localized Markdown."""
    L = _lbl(language)
    lines: list[str] = [
        f"# {L['report_title']}",
        "",
        f"**{L['contributors']}:** {', '.join(report.contributing_agents) or '-'}",
        "",
        f"## {L['exec_summary']}",
        "",
        report.executive_summary.strip(),
        "",
        f"## {L['agreed_findings']} ({len(report.agreed_findings)})",
        "",
    ]

    if not report.agreed_findings:
        lines.append(f"_{L['no_findings']}_")
        lines.append("")
    else:
        for f in report.agreed_findings:
            lines.extend([
                f"### {f.id} — {f.title} (`{f.severity}` / `{f.category}`)",
                "",
                f"- **{L['agreed_by']}:** {', '.join(f.agreed_by) or '-'}",
                f"- **{L['source_ids']}:** {', '.join(f.source_finding_ids) or '-'}",
                f"- **{L['description']}:** {f.description}",
                f"- **{L['impact']}:** {f.impact}",
            ])
            if f.root_cause:
                lines.append(f"- **{L['root_cause']}:** {f.root_cause}")
            if f.suggested_fix:
                lines.append(f"- **{L['suggested_fix']}:** {f.suggested_fix}")
            if f.evidence:
                lines.append(f"- **{L['evidence']}:**")
                for ev in f.evidence:
                    lines.append(
                        f"  - `{ev.file_path}:{ev.line_range}` (`{ev.snippet_or_symbol}`)"
                    )
            lines.append("")

    if report.unresolved_disagreements:
        lines.extend([f"## {L['unresolved']}", ""])
        for item in report.unresolved_disagreements:
            lines.append(f"- {item}")
        lines.append("")

    if report.open_questions:
        lines.extend([f"## {L['open_questions']}", ""])
        for q in report.open_questions:
            lines.append(f"- {q}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def render_plan_markdown(plan: FinalImplementationPlan, language: str = "tr") -> str:
    """Render a FinalImplementationPlan as clean, shareable localized Markdown."""
    L = _lbl(language)
    ordered_steps = sorted(plan.steps, key=lambda s: s.order)
    lines: list[str] = [
        f"# {L['plan_title']}",
        "",
        f"**{L['approving_team']}:** {', '.join(plan.agreed_by) or '-'}",
        "",
        f"## {L['summary']}",
        "",
        plan.summary.strip(),
        "",
        f"## {L['impl_steps']} ({len(ordered_steps)})",
        "",
    ]

    for step in ordered_steps:
        deps = ", ".join(step.dependencies) if step.dependencies else L["none"]
        files = ", ".join(f"`{p}`" for p in step.target_files) if step.target_files else "-"
        lines.extend([
            f"### {step.order}. {step.id} — {step.title}",
            "",
            f"- **{L['target_files']}:** {files}",
            f"- **{L['dependencies']}:** {deps}",
            f"- **{L['rationale']}:** {step.rationale}",
            f"- **{L['exact_changes']}:** {step.exact_changes}",
            f"- **{L['verification']}:** {step.verification}",
            f"- **{L['rollback']}:** {step.rollback_note}",
            "",
        ])

    if plan.risks_and_mitigations:
        lines.extend([f"## {L['risks']}", ""])
        for risk in plan.risks_and_mitigations:
            lines.append(f"- {risk}")
        lines.append("")

    if plan.verification_checklist:
        lines.extend([f"## {L['verif_checklist']}", ""])
        for item in plan.verification_checklist:
            lines.append(f"- [ ] {item}")
        lines.append("")

    lines.extend([
        f"## {L['overall_rollback']}",
        "",
        plan.rollback_plan.strip(),
        "",
    ])

    return "\n".join(lines).strip() + "\n"


def render_playbook_markdown(playbook: FinalProjectPlaybook, language: str = "tr") -> str:
    """Render a FinalProjectPlaybook as clean, shareable localized Markdown."""
    L = _lbl(language)
    lines: list[str] = [
        f"# {L['playbook_title']}",
        "",
        f"**{L['approving_team']}:** {', '.join(playbook.agreed_by) or '-'}",
        "",
        f"## {L['summary']}",
        "",
        playbook.summary.strip(),
        "",
        f"## {L['task_list']} ({len(playbook.task_list)})",
        "",
    ]

    for task in playbook.task_list:
        deps = ", ".join(task.depends_on) if task.depends_on else L["none"]
        lines.extend([
            f"### {task.id} — {task.title} (`{task.priority}` / `{task.phase_group}` · {task.estimated_effort})",
            "",
            f"- **{L['dependencies']}:** {deps}",
            f"- **{L['description']}:** {task.description}",
        ])
        if task.acceptance_criteria:
            lines.append(f"- **{L['acceptance_criteria']}:**")
            for crit in task.acceptance_criteria:
                lines.append(f"  - [ ] {crit}")
        lines.append("")

    if playbook.checklists:
        lines.extend([f"## {L['checklists']}", ""])
        for grp in playbook.checklists:
            lines.append(f"### {grp.name}")
            lines.append("")
            for item in grp.items:
                lines.append(f"- [ ] {item}")
            lines.append("")

    if playbook.tech_stack:
        lines.extend([
            f"## {L['tech_stack']}",
            "",
            f"| {L['col_tech']} | {L['col_cat']} | {L['col_purpose']} | {L['col_ver']} | {L['col_rationale']} |",
            "| --- | --- | --- | --- | --- |",
        ])
        for t in playbook.tech_stack:
            row = [
                str(x).replace("|", "/")
                for x in (t.name, t.category, t.purpose, t.version_or_constraint, t.rationale)
            ]
            lines.append("| " + " | ".join(row) + " |")
        lines.append("")

    if playbook.project_workflows:
        lines.extend([f"## {L['workflows']}", ""])
        for wf in playbook.project_workflows:
            lines.extend([
                f"### {wf.id} — {wf.title}",
                "",
                f"- **{L['when_to_use']}:** {wf.when_to_use}",
                "",
            ])
            for idx, step in enumerate(wf.steps, start=1):
                lines.append(f"{idx}. {step}")
            lines.append("")

    if playbook.project_rules:
        lines.extend([f"## {L['rules']}", ""])
        for r in playbook.project_rules:
            lines.extend([
                f"### {r.id} — {r.title}",
                "",
                f"- **{L['rule']}:** {r.rule}",
                f"- **{L['rationale']}:** {r.rationale}",
                f"- **{L['enforcement']}:** {r.enforcement}",
                "",
            ])

    if playbook.recommended_skills:
        lines.extend([f"## {L['recommended_skills']} ({len(playbook.recommended_skills)})", ""])
        for sk in playbook.recommended_skills:
            lines.extend([
                f"### {sk.id} — {sk.name} (`{sk.slug}`)",
                "",
                f"- **{L['trigger_when']}:** {sk.trigger_when}",
                f"- **{L['purpose']}:** {sk.purpose}",
            ])
            if sk.key_instructions:
                lines.append(f"- **{L['key_instructions']}:**")
                for inst in sk.key_instructions:
                    lines.append(f"  - {inst}")
            if sk.skill_md_draft.strip():
                lines.extend([
                    "",
                    "```markdown",
                    sk.skill_md_draft.strip(),
                    "```",
                ])
            lines.append("")

    return "\n".join(lines).strip() + "\n"


def _render_entry_markdown(entry: dict[str, Any], language: str = "tr") -> list[str]:
    L = _lbl(language)
    phase_map = {
        "analysis": L["phase_analysis"],
        "planning": L["phase_planning"],
        "playbook": L["phase_playbook"],
    }
    phase_label = phase_map.get(str(entry.get("phase")), str(entry.get("phase")))
    lines: list[str] = [
        f"#### {entry.get('codename', '?')} — {phase_label} · {L['round']} {entry.get('round_number')} (`{entry.get('round_type')}` · {float(entry.get('duration_seconds') or 0):.1f}s)",
        "",
    ]
    payload = entry.get("payload")
    if not entry.get("success") or not payload:
        lines.append(f"**{L['error']}:** {entry.get('error') or L['unknown_error']}")
        lines.append("")
        return lines

    if entry.get("round_type") == "synthesis":
        summary_text = payload.get("executive_summary") or payload.get("summary") or L["synthesis_note"]
        lines.append(str(summary_text))
        lines.append("")
        return lines

    if payload.get("summary"):
        lines.append(str(payload["summary"]))
        lines.append("")

    for key, title in (
        ("findings", L["findings"]),
        ("updated_findings", L["updated_findings"]),
        ("newly_discovered_findings", L["new_findings"]),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{title}:**")
            for f in items:
                ev = ", ".join(
                    f"`{e.get('file_path')}:{e.get('line_range')}`"
                    for e in (f.get("evidence") or [])
                )
                suffix = f" ({ev})" if ev else ""
                lines.append(
                    f"- **{f.get('id')}** (`{f.get('severity')}` / `{f.get('category')}`) — **{f.get('title')}**: {f.get('description')}{suffix}"
                )
                if f.get("root_cause"):
                    lines.append(f"  - *{L['root_cause']}:* {f['root_cause']}")
                if f.get("suggested_fix"):
                    lines.append(f"  - *{L['suggested_fix']}:* {f['suggested_fix']}")
            lines.append("")

    for key, title in (
        ("steps", L["plan_steps"]),
        ("updated_steps", L["updated_steps"]),
        ("missing_steps", L["missing_steps"]),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{title}:**")
            for s in items:
                lines.append(
                    f"- **{s.get('id')}** (#{s.get('order')}) — **{s.get('title')}**: {s.get('exact_changes')}"
                )
            lines.append("")

    critiques = payload.get("critiques") or []
    if critiques:
        lines.append(f"**{L['critiques']}:**")
        for c in critiques:
            tid = (
                c.get("target_finding_id")
                or c.get("target_step_id")
                or c.get("target_item_id")
            )
            sug = f" _{L['suggestion']}: {c['suggested_change']}_" if c.get("suggested_change") else ""
            lines.append(
                f"- **@{c.get('target_agent')}** (`{tid}` · `{c.get('stance')}`): {c.get('rationale')}{sug}"
            )
        lines.append("")

    responses = payload.get("responses") or []
    if responses:
        lines.append(f"**{L['responses']}:**")
        for r in responses:
            tid = r.get("finding_id") or r.get("step_id") or r.get("item_id")
            lines.append(
                f"- **@{r.get('from_agent')}** (`{tid}` · `{r.get('resolution')}`): {r.get('response')}"
            )
        ready = L["yes"] if payload.get("ready_for_consensus") else L["no"]
        lines.append(f"- **{L['ready_for_consensus']}:** {ready}")
        lines.append("")

    resolutions = payload.get("resolutions") or []
    if resolutions:
        lines.append(f"**{L['hybrid_resolutions']}:**")
        for res in resolutions:
            lines.append(f"- **{res.get('topic_id')} — {res.get('topic_title')}**: {res.get('recommended_synthesis')}")
            for alt in res.get("hybrid_alternatives") or []:
                mark = f" ({L['recommended_tag']})" if alt.get("recommended") else ""
                lines.append(f"  - **{alt.get('label')}{mark}**: {alt.get('description')}")
        lines.append("")

    if entry.get("round_type") in ("report_signoff", "plan_signoff", "playbook_signoff"):
        approved = bool(payload.get("approved"))
        lines.append(
            f"- **{L['final_signoff']}:** {L['approved_yes'] if approved else L['revision_req_badge']}"
        )
        for req in payload.get("revision_requests") or []:
            lines.append(f"  - {L['revision_req_item']}: {req}")
        for pt in payload.get("praise_or_confirmed_points") or []:
            lines.append(f"  - {L['confirmed_point']}: {pt}")
        lines.append("")

    for key, label in (
        ("task_list", L["tasks"]),
        ("updated_task_list", L["updated_tasks"]),
        ("missing_tasks", L["missing_tasks"]),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for t in items:
                lines.append(f"- **{t.get('id')}** (`{t.get('priority')}`) — {t.get('title')}")
            lines.append("")

    for key, label in (
        ("project_rules", L["rules_short"]),
        ("updated_rules", L["updated_rules"]),
        ("missing_rules", L["missing_rules"]),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for r in items:
                lines.append(f"- **{r.get('id')}** — {r.get('title')}: {r.get('rule')}")
            lines.append("")

    for key, label in (
        ("recommended_skills", L["skills_short"]),
        ("updated_skills", L["updated_skills"]),
        ("missing_skills", L["missing_skills"]),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for sk in items:
                lines.append(f"- **{sk.get('id')}** (`{sk.get('slug')}`) — {sk.get('name')}")
            lines.append("")

    for key, label in (
        ("checklists", L["checklists_short"]),
        ("updated_checklists", L["updated_checklists"]),
    ):
        groups = payload.get(key) or []
        if groups:
            lines.append(f"**{label} ({len(groups)}):**")
            for g in groups:
                lines.append(f"- **{g.get('name')}** ({len(g.get('items') or [])} {L['items_unit']})")
                for item in g.get("items") or []:
                    lines.append(f"  - [ ] {item}")
            lines.append("")

    for key, label in (
        ("tech_stack", L["tech_short"]),
        ("updated_tech_stack", L["updated_tech"]),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for t in items:
                ver = f" (`{t.get('version_or_constraint')}`)" if t.get("version_or_constraint") else ""
                lines.append(
                    f"- **{t.get('name')}** ({t.get('category')}){ver} — {t.get('purpose')}"
                )
            lines.append("")

    for key, label in (
        ("project_workflows", L["workflows_short"]),
        ("updated_workflows", L["updated_workflows"]),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for wf in items:
                lines.append(f"- **{wf.get('id')}** — {wf.get('title')}")
                if wf.get("when_to_use"):
                    lines.append(f"  - *{L['when_short']}:* {wf['when_to_use']}")
                for step in wf.get("steps") or []:
                    lines.append(f"  - {step}")
            lines.append("")

    return lines


def render_session_bundle_markdown(
    *,
    session: dict[str, Any],
    entries: list[dict[str, Any]],
    notes: list[dict[str, Any]],
    matrices: dict[str, dict[str, Any]],
    report_artifact: dict[str, Any] | None,
    plan_artifact: dict[str, Any] | None,
    playbook_artifact: dict[str, Any] | None = None,
    telemetry: dict[str, Any] | None = None,
    language: str | None = None,
) -> str:
    """Render the full localized session audit bundle."""
    lang = (language or str(session.get("language") or "tr")).strip().lower()
    L = _lbl(lang)
    codenames = [p.get("codename", "?") for p in (session.get("team") or [])]
    lines: list[str] = [
        f"# {L['archive_title']} — {session.get('title', session.get('id'))}",
        "",
        f"- **{L['session_id']}:** `{session.get('id')}`",
        f"- **{L['target_dir']}:** `{session.get('target_dir')}`",
        f"- **{L['task']}:** {session.get('task')}",
        f"- **{L['team_codenames']}:** {', '.join(codenames) or '-'}",
        f"- **{L['status']}:** `{session.get('status')}` ({session.get('phase')} · {L['round']} {session.get('current_round')}/{session.get('max_rounds')})",
        "",
    ]

    if telemetry:
        lines.extend([
            f"## {L['telemetry_title']}",
            "",
            f"- **{L['total_duration']}:** {_format_duration(float(telemetry.get('total_duration_seconds') or 0.0), lang)}",
            f"- **{L['total_tokens']}:** {int(telemetry.get('total_tokens') or 0):,}",
        ])
        phases_data = telemetry.get("phases") or {}
        for phase_key, phase_label in (
            ("analysis", L["phase1_short"]),
            ("planning", L["phase2_short"]),
            ("playbook", L["phase3_short"]),
        ):
            pd = phases_data.get(phase_key)
            if pd and int(pd.get("entry_count") or 0) > 0:
                lines.append(
                    f"- **{phase_label}:** {_format_duration(float(pd.get('duration_seconds') or 0.0), lang)} · "
                    f"{int(pd.get('total_tokens') or 0):,} tok ({int(pd.get('entry_count') or 0)} {L['entries_unit']})"
                )
        lines.append("")

    for phase_key, title in (
        ("analysis", L["matrix_analysis"]),
        ("planning", L["matrix_planning"]),
        ("playbook", L["matrix_playbook"]),
    ):
        mat = matrices.get(phase_key)
        if not mat or not mat.get("rows"):
            continue
        mat_codenames = mat.get("codenames") or codenames
        lines.extend([
            f"## {title} ({mat.get('agreed_items', 0)}/{mat.get('total_items', 0)} {L['consensus_word']})",
            "",
            f"| ID | {L['col_title']} | " + " | ".join(mat_codenames) + " |",
            "| --- | --- | " + " | ".join("---" for _ in mat_codenames) + " |",
        ])
        for row in mat["rows"]:
            stances = [row.get("stances", {}).get(cn, "PENDING") for cn in mat_codenames]
            safe_title = str(row.get("title", "")).replace("|", "/")
            lines.append(f"| `{row.get('id')}` | {safe_title} | " + " | ".join(stances) + " |")
        lines.append("")

    timeline: list[tuple[str, str, dict[str, Any]]] = []
    for e in entries:
        timeline.append((str(e.get("created_at", "")), "entry", e))
    for n in notes:
        timeline.append((str(n.get("created_at", "")), "note", n))
    timeline.sort(key=lambda item: item[0])

    lines.extend([f"## {L['timeline_title']}", ""])
    if not timeline:
        lines.append(f"_{L['no_entries']}_")
        lines.append("")
    else:
        for _ts, kind, item in timeline:
            if kind == "note":
                lines.extend([
                    f"#### {L['human_note']} ({item.get('phase')} · {L['round']} {item.get('round_number')})",
                    "",
                    str(item.get("content", "")),
                    "",
                ])
            else:
                lines.extend(_render_entry_markdown(item, lang))

    if report_artifact and report_artifact.get("markdown"):
        lines.extend(["---", "", str(report_artifact["markdown"]).strip(), ""])

    if plan_artifact and plan_artifact.get("markdown"):
        lines.extend(["---", "", str(plan_artifact["markdown"]).strip(), ""])

    if playbook_artifact and playbook_artifact.get("markdown"):
        lines.extend(["---", "", str(playbook_artifact["markdown"]).strip(), ""])

    return "\n".join(lines).strip() + "\n"
