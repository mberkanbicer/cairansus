export interface PlaybookFileEntry {
  filename: string
  label: string
  content: string
}

export function buildPlaybookFiles(payload: Record<string, any> | null | undefined): PlaybookFileEntry[] {
  if (!payload) return []
  const files: PlaybookFileEntry[] = []

  const tasks: any[] = Array.isArray(payload.task_list) ? payload.task_list : []
  if (tasks.length > 0) {
    const lines = ['# Görev Listesi (TASK_LIST)', '']
    for (const t of tasks) {
      const deps = Array.isArray(t.depends_on) && t.depends_on.length > 0 ? t.depends_on.join(', ') : 'Yok'
      lines.push(`## ${t.id} — ${t.title} (\`${t.priority}\` / \`${t.phase_group}\` · ${t.estimated_effort})`)
      lines.push(`- **Bağımlılıklar:** ${deps}`)
      lines.push(`- **Açıklama:** ${t.description}`)
      if (Array.isArray(t.acceptance_criteria) && t.acceptance_criteria.length > 0) {
        lines.push('- **Kabul Kriterleri:**')
        for (const c of t.acceptance_criteria) lines.push(`  - [ ] ${c}`)
      }
      lines.push('')
    }
    files.push({ filename: 'TASK_LIST.md', label: 'Görevler', content: lines.join('\n').trim() + '\n' })
  }

  const checklists: any[] = Array.isArray(payload.checklists) ? payload.checklists : []
  if (checklists.length > 0) {
    const lines = ['# Kontrol Listeleri (CHECKLIST)', '']
    for (const g of checklists) {
      lines.push(`## ${g.name}`)
      lines.push('')
      for (const item of Array.isArray(g.items) ? g.items : []) {
        lines.push(`- [ ] ${item}`)
      }
      lines.push('')
    }
    files.push({ filename: 'CHECKLIST.md', label: 'Checklist', content: lines.join('\n').trim() + '\n' })
  }

  const tech: any[] = Array.isArray(payload.tech_stack) ? payload.tech_stack : []
  if (tech.length > 0) {
    const lines = [
      '# Teknoloji & Araç Listesi (TECH_STACK)',
      '',
      '| Teknoloji | Kategori | Amaç | Kısıt / Sürüm | Gerekçe |',
      '| --- | --- | --- | --- | --- |',
    ]
    for (const t of tech) {
      const vals = [t.name, t.category, t.purpose, t.version_or_constraint, t.rationale].map((v) =>
        String(v ?? '').replace(/\|/g, '/')
      )
      lines.push(`| ${vals.join(' | ')} |`)
    }
    files.push({ filename: 'TECH_STACK.md', label: 'Teknoloji', content: lines.join('\n').trim() + '\n' })
  }

  const workflows: any[] = Array.isArray(payload.project_workflows) ? payload.project_workflows : []
  if (workflows.length > 0) {
    const lines = ['# Projeye Özgü İzlenecek Yollar (WORKFLOWS)', '']
    for (const wf of workflows) {
      lines.push(`## ${wf.id} — ${wf.title}`)
      lines.push(`- **Ne zaman:** ${wf.when_to_use}`)
      lines.push('')
      const steps = Array.isArray(wf.steps) ? wf.steps : []
      steps.forEach((s: string, i: number) => lines.push(`${i + 1}. ${s}`))
      lines.push('')
    }
    files.push({ filename: 'WORKFLOWS.md', label: 'Akışlar', content: lines.join('\n').trim() + '\n' })
  }

  const rules: any[] = Array.isArray(payload.project_rules) ? payload.project_rules : []
  if (rules.length > 0) {
    const lines = ['# Uyulması Gereken Kurallar (PROJECT_RULES)', '']
    for (const r of rules) {
      lines.push(`## ${r.id} — ${r.title}`)
      lines.push(`- **Kural:** ${r.rule}`)
      lines.push(`- **Gerekçe:** ${r.rationale}`)
      lines.push(`- **Denetim:** ${r.enforcement}`)
      lines.push('')
    }
    files.push({ filename: 'PROJECT_RULES.md', label: 'Kurallar', content: lines.join('\n').trim() + '\n' })
  }

  const skills: any[] = Array.isArray(payload.recommended_skills) ? payload.recommended_skills : []
  for (const sk of skills) {
    const slug = String(sk.slug || sk.id || 'skill').trim().replace(/[^a-zA-Z0-9_-]/g, '-')
    const draft = String(sk.skill_md_draft ?? '').trim()
    const fallback = [
      '---',
      `name: ${slug}`,
      `description: ${String(sk.purpose ?? sk.name ?? '').replace(/\n/g, ' ')}`,
      '---',
      '',
      `# ${sk.name ?? slug}`,
      '',
      `**Tetiklenme:** ${sk.trigger_when ?? '-'}`,
      '',
      ...(Array.isArray(sk.key_instructions) ? sk.key_instructions.map((i: string) => `- ${i}`) : []),
    ].join('\n')
    files.push({
      filename: `.agents/skills/${slug}/SKILL.md`,
      label: sk.name ?? slug,
      content: (draft || fallback) + '\n',
    })
  }

  return files
}
