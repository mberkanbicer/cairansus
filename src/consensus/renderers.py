"""Pure-Python Markdown renderers for Consensus reports, plans, and session bundles."""

from __future__ import annotations

from typing import Any

from consensus.schemas import (
    ConsensusReport,
    FinalImplementationPlan,
    FinalProjectPlaybook,
)


def render_report_markdown(report: ConsensusReport) -> str:
    """Render a ConsensusReport as clean, shareable Markdown."""
    lines: list[str] = [
        "# Ortak Analiz Raporu",
        "",
        f"**Katkıda Bulunanlar:** {', '.join(report.contributing_agents) or '-'}",
        "",
        "## Yönetici Özeti",
        "",
        report.executive_summary.strip(),
        "",
        f"## Uzlaşılan Bulgular ({len(report.agreed_findings)})",
        "",
    ]

    if not report.agreed_findings:
        lines.append("_Uzlaşılan bulgu kaydedilmedi._")
        lines.append("")
    else:
        for f in report.agreed_findings:
            lines.extend([
                f"### {f.id} — {f.title} (`{f.severity}` / `{f.category}`)",
                "",
                f"- **Onaylayanlar:** {', '.join(f.agreed_by) or '-'}",
                f"- **Kaynak Bulgu ID'leri:** {', '.join(f.source_finding_ids) or '-'}",
                f"- **Açıklama:** {f.description}",
                f"- **Etki:** {f.impact}",
            ])
            if f.root_cause:
                lines.append(f"- **Kök Neden:** {f.root_cause}")
            if f.suggested_fix:
                lines.append(f"- **Önerilen Çözüm:** {f.suggested_fix}")
            if f.evidence:
                lines.append("- **Kanıtlar:**")
                for ev in f.evidence:
                    lines.append(
                        f"  - `{ev.file_path}:{ev.line_range}` (`{ev.snippet_or_symbol}`)"
                    )
            lines.append("")

    if report.unresolved_disagreements:
        lines.extend(["## Çözülmemiş Görüş Ayrılıkları", ""])
        for item in report.unresolved_disagreements:
            lines.append(f"- {item}")
        lines.append("")

    if report.open_questions:
        lines.extend(["## Açık Sorular", ""])
        for q in report.open_questions:
            lines.append(f"- {q}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def render_plan_markdown(plan: FinalImplementationPlan) -> str:
    """Render a FinalImplementationPlan as clean, shareable Markdown."""
    ordered_steps = sorted(plan.steps, key=lambda s: s.order)
    lines: list[str] = [
        "# Adım Adım Uygulama Planı",
        "",
        f"**Onaylayan Ekip:** {', '.join(plan.agreed_by) or '-'}",
        "",
        "## Özet",
        "",
        plan.summary.strip(),
        "",
        f"## Uygulama Adımları ({len(ordered_steps)})",
        "",
    ]

    for step in ordered_steps:
        deps = ", ".join(step.dependencies) if step.dependencies else "Yok"
        files = ", ".join(f"`{p}`" for p in step.target_files) if step.target_files else "-"
        lines.extend([
            f"### {step.order}. {step.id} — {step.title}",
            "",
            f"- **Hedef Dosyalar:** {files}",
            f"- **Bağımlılıklar:** {deps}",
            f"- **Gerekçe:** {step.rationale}",
            f"- **Değişiklik Detayı:** {step.exact_changes}",
            f"- **Doğrulama:** {step.verification}",
            f"- **Geri Alma (Rollback):** {step.rollback_note}",
            "",
        ])

    if plan.risks_and_mitigations:
        lines.extend(["## Riskler ve Azaltma Stratejileri", ""])
        for risk in plan.risks_and_mitigations:
            lines.append(f"- {risk}")
        lines.append("")

    if plan.verification_checklist:
        lines.extend(["## Doğrulama Kontrol Listesi", ""])
        for item in plan.verification_checklist:
            lines.append(f"- [ ] {item}")
        lines.append("")

    lines.extend([
        "## Genel Geri Alma Planı",
        "",
        plan.rollback_plan.strip(),
        "",
    ])

    return "\n".join(lines).strip() + "\n"


def render_playbook_markdown(playbook: FinalProjectPlaybook) -> str:
    """Render a FinalProjectPlaybook as clean, shareable Markdown."""
    lines: list[str] = [
        "# Proje Kiti (Task List, Checklist, Teknoloji, Kurallar & Skiller)",
        "",
        f"**Onaylayan Ekip:** {', '.join(playbook.agreed_by) or '-'}",
        "",
        "## Özet",
        "",
        playbook.summary.strip(),
        "",
        f"## Görev Listesi ({len(playbook.task_list)})",
        "",
    ]

    for task in playbook.task_list:
        deps = ", ".join(task.depends_on) if task.depends_on else "Yok"
        lines.extend([
            f"### {task.id} — {task.title} (`{task.priority}` / `{task.phase_group}` · {task.estimated_effort})",
            "",
            f"- **Bağımlılıklar:** {deps}",
            f"- **Açıklama:** {task.description}",
        ])
        if task.acceptance_criteria:
            lines.append("- **Kabul Kriterleri:**")
            for crit in task.acceptance_criteria:
                lines.append(f"  - [ ] {crit}")
        lines.append("")

    if playbook.checklists:
        lines.extend(["## Kontrol Listeleri (Checklists)", ""])
        for grp in playbook.checklists:
            lines.append(f"### {grp.name}")
            lines.append("")
            for item in grp.items:
                lines.append(f"- [ ] {item}")
            lines.append("")

    if playbook.tech_stack:
        lines.extend([
            "## Teknoloji & Araç Listesi",
            "",
            "| Teknoloji | Kategori | Amaç | Kısıt / Sürüm | Gerekçe |",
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
        lines.extend(["## Projeye Özgü İzlenmesi Gereken Yollar", ""])
        for wf in playbook.project_workflows:
            lines.extend([
                f"### {wf.id} — {wf.title}",
                "",
                f"- **Ne zaman kullanılır:** {wf.when_to_use}",
                "",
            ])
            for idx, step in enumerate(wf.steps, start=1):
                lines.append(f"{idx}. {step}")
            lines.append("")

    if playbook.project_rules:
        lines.extend(["## Uyulması Gereken Kurallar", ""])
        for r in playbook.project_rules:
            lines.extend([
                f"### {r.id} — {r.title}",
                "",
                f"- **Kural:** {r.rule}",
                f"- **Gerekçe:** {r.rationale}",
                f"- **Denetim / Uygulama:** {r.enforcement}",
                "",
            ])

    if playbook.recommended_skills:
        lines.extend([f"## Önerilen Projeye Özgü Skiller ({len(playbook.recommended_skills)})", ""])
        for sk in playbook.recommended_skills:
            lines.extend([
                f"### {sk.id} — {sk.name} (`{sk.slug}`)",
                "",
                f"- **Tetiklenme:** {sk.trigger_when}",
                f"- **Amaç:** {sk.purpose}",
            ])
            if sk.key_instructions:
                lines.append("- **Temel Talimatlar:**")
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


def _render_entry_markdown(entry: dict[str, Any]) -> list[str]:
    phase_map = {
        "analysis": "Faz 1: Analiz",
        "planning": "Faz 2: Planlama",
        "playbook": "Faz 3: Proje Kiti",
    }
    phase_label = phase_map.get(str(entry.get("phase")), str(entry.get("phase")))
    lines: list[str] = [
        f"#### {entry.get('codename', '?')} — {phase_label} · Tur {entry.get('round_number')} (`{entry.get('round_type')}` · {float(entry.get('duration_seconds') or 0):.1f}s)",
        "",
    ]
    payload = entry.get("payload")
    if not entry.get("success") or not payload:
        lines.append(f"**Hata:** {entry.get('error') or 'Bilinmeyen hata'}")
        lines.append("")
        return lines

    if payload.get("summary"):
        lines.append(str(payload["summary"]))
        lines.append("")

    for key, title in (
        ("findings", "Bulgular"),
        ("updated_findings", "Güncellenmiş Bulgular"),
        ("newly_discovered_findings", "Yeni Keşfedilen Bulgular"),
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
                    lines.append(f"  - *Kök Neden:* {f['root_cause']}")
                if f.get("suggested_fix"):
                    lines.append(f"  - *Önerilen Çözüm:* {f['suggested_fix']}")
            lines.append("")

    for key, title in (
        ("steps", "Plan Adımları"),
        ("updated_steps", "Güncellenmiş Plan Adımları"),
        ("missing_steps", "Eksik Adımlar"),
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
        lines.append("**Çapraz Eleştiriler:**")
        for c in critiques:
            tid = (
                c.get("target_finding_id")
                or c.get("target_step_id")
                or c.get("target_item_id")
            )
            sug = f" _Öneri: {c['suggested_change']}_" if c.get("suggested_change") else ""
            lines.append(
                f"- **@{c.get('target_agent')}** (`{tid}` · `{c.get('stance')}`): {c.get('rationale')}{sug}"
            )
        lines.append("")

    responses = payload.get("responses") or []
    if responses:
        lines.append("**Savunma ve Yanıtlar:**")
        for r in responses:
            tid = r.get("finding_id") or r.get("step_id") or r.get("item_id")
            lines.append(
                f"- **@{r.get('from_agent')}** (`{tid}` · `{r.get('resolution')}`): {r.get('response')}"
            )
        ready = "Evet" if payload.get("ready_for_consensus") else "Hayır"
        lines.append(f"- **Uzlaşıya hazır:** {ready}")
        lines.append("")

    resolutions = payload.get("resolutions") or []
    if resolutions:
        lines.append("**Hibrit Alternatif Sentezleri:**")
        for res in resolutions:
            lines.append(f"- **{res.get('topic_id')} — {res.get('topic_title')}**: {res.get('recommended_synthesis')}")
            for alt in res.get("hybrid_alternatives") or []:
                mark = " (Önerilen)" if alt.get("recommended") else ""
                lines.append(f"  - **{alt.get('label')}{mark}**: {alt.get('description')}")
        lines.append("")

    if entry.get("round_type") in ("report_signoff", "plan_signoff", "playbook_signoff"):
        approved = bool(payload.get("approved"))
        lines.append(f"- **Nihai Onay:** {'✓ Onaylandı' if approved else '↻ Revize İstendi'}")
        for req in payload.get("revision_requests") or []:
            lines.append(f"  - Revize isteği: {req}")
        for pt in payload.get("praise_or_confirmed_points") or []:
            lines.append(f"  - Doğrulanan nokta: {pt}")
        lines.append("")

    for key, label in (
        ("task_list", "Görevler"),
        ("updated_task_list", "Güncellenmiş Görevler"),
        ("missing_tasks", "Eksik Görevler"),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for t in items:
                lines.append(f"- **{t.get('id')}** (`{t.get('priority')}`) — {t.get('title')}")
            lines.append("")

    for key, label in (
        ("project_rules", "Kurallar"),
        ("updated_rules", "Güncellenmiş Kurallar"),
        ("missing_rules", "Eksik Kurallar"),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for r in items:
                lines.append(f"- **{r.get('id')}** — {r.get('title')}: {r.get('rule')}")
            lines.append("")

    for key, label in (
        ("recommended_skills", "Önerilen Skiller"),
        ("updated_skills", "Güncellenmiş Skiller"),
        ("missing_skills", "Eksik Skiller"),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for sk in items:
                lines.append(f"- **{sk.get('id')}** (`{sk.get('slug')}`) — {sk.get('name')}")
            lines.append("")

    for key, label in (
        ("checklists", "Kontrol Listeleri"),
        ("updated_checklists", "Güncellenmiş Kontrol Listeleri"),
    ):
        groups = payload.get(key) or []
        if groups:
            lines.append(f"**{label} ({len(groups)}):**")
            for g in groups:
                lines.append(f"- **{g.get('name')}** ({len(g.get('items') or [])} madde)")
                for item in g.get("items") or []:
                    lines.append(f"  - [ ] {item}")
            lines.append("")

    for key, label in (
        ("tech_stack", "Teknoloji Listesi"),
        ("updated_tech_stack", "Güncellenmiş Teknoloji Listesi"),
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
        ("project_workflows", "İş Akışları"),
        ("updated_workflows", "Güncellenmiş İş Akışları"),
    ):
        items = payload.get(key) or []
        if items:
            lines.append(f"**{label} ({len(items)}):**")
            for wf in items:
                lines.append(f"- **{wf.get('id')}** — {wf.get('title')}")
                if wf.get("when_to_use"):
                    lines.append(f"  - *Ne zaman:* {wf['when_to_use']}")
                for step in wf.get("steps") or []:
                    lines.append(f"  - {step}")
            lines.append("")

    return lines


def _format_duration_tr(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    if secs < 60:
        return f"{secs}s"
    mins, rem = divmod(secs, 60)
    if mins < 60:
        return f"{mins}dk {rem:02d}s"
    hours, rem_mins = divmod(mins, 60)
    return f"{hours}sa {rem_mins:02d}dk"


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
) -> str:
    """Render the full session audit bundle (metadata, matrices, transcript, report, plan, playbook)."""
    codenames = [p.get("codename", "?") for p in (session.get("team") or [])]
    lines: list[str] = [
        f"# Cairensus Tam Oturum Arşivi — {session.get('title', session.get('id'))}",
        "",
        f"- **Oturum ID:** `{session.get('id')}`",
        f"- **Hedef Klasör:** `{session.get('target_dir')}`",
        f"- **Görev:** {session.get('task')}",
        f"- **Ekip (Kod Adları):** {', '.join(codenames) or '-'}",
        f"- **Durum:** `{session.get('status')}` ({session.get('phase')} · Tur {session.get('current_round')}/{session.get('max_rounds')})",
        "",
    ]

    if telemetry:
        lines.extend([
            "## Süre & Token Özeti",
            "",
            f"- **Toplam Süre:** {_format_duration_tr(float(telemetry.get('total_duration_seconds') or 0.0))}",
            f"- **Toplam Token:** {int(telemetry.get('total_tokens') or 0):,}",
        ])
        phases_data = telemetry.get("phases") or {}
        for phase_key, phase_label in (
            ("analysis", "Faz 1 (Analiz)"),
            ("planning", "Faz 2 (Planlama)"),
            ("playbook", "Faz 3 (Proje Kiti)"),
        ):
            pd = phases_data.get(phase_key)
            if pd and int(pd.get("entry_count") or 0) > 0:
                lines.append(
                    f"- **{phase_label}:** {_format_duration_tr(float(pd.get('duration_seconds') or 0.0))} · "
                    f"{int(pd.get('total_tokens') or 0):,} tok ({int(pd.get('entry_count') or 0)} kayıt)"
                )
        lines.append("")

    for phase_key, title in (
        ("analysis", "Analiz Uzlaşı Matrisi"),
        ("planning", "Planlama Uzlaşı Matrisi"),
        ("playbook", "Proje Kiti Uzlaşı Matrisi"),
    ):
        mat = matrices.get(phase_key)
        if not mat or not mat.get("rows"):
            continue
        mat_codenames = mat.get("codenames") or codenames
        lines.extend([
            f"## {title} ({mat.get('agreed_items', 0)}/{mat.get('total_items', 0)} uzlaşı)",
            "",
            "| ID | Başlık | " + " | ".join(mat_codenames) + " |",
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

    lines.extend(["## Kronolojik Tartışma Kaydı", ""])
    if not timeline:
        lines.append("_Henüz kayıt yok._")
        lines.append("")
    else:
        for _ts, kind, item in timeline:
            if kind == "note":
                lines.extend([
                    f"#### İnsan Yönlendirme Notu ({item.get('phase')} · Tur {item.get('round_number')})",
                    "",
                    str(item.get("content", "")),
                    "",
                ])
            else:
                lines.extend(_render_entry_markdown(item))

    if report_artifact and report_artifact.get("markdown"):
        lines.extend(["---", "", str(report_artifact["markdown"]).strip(), ""])

    if plan_artifact and plan_artifact.get("markdown"):
        lines.extend(["---", "", str(plan_artifact["markdown"]).strip(), ""])

    if playbook_artifact and playbook_artifact.get("markdown"):
        lines.extend(["---", "", str(playbook_artifact["markdown"]).strip(), ""])

    return "\n".join(lines).strip() + "\n"
