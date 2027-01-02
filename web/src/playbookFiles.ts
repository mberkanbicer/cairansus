export interface PlaybookFileEntry {
  filename: string
  label: string
  content: string
}

type TranslateFn = (key: string, params?: Record<string, string | number>) => string

export function buildPlaybookFiles(
  payload: Record<string, any> | null | undefined,
  t: TranslateFn
): PlaybookFileEntry[] {
  if (!payload) return []
  const files: PlaybookFileEntry[] = []

  const tasks: any[] = Array.isArray(payload.task_list) ? payload.task_list : []
  if (tasks.length > 0) {
    const lines = [`# ${t('playbookFile.taskListTitle')}`, '']
    for (const task of tasks) {
      const deps =
        Array.isArray(task.depends_on) && task.depends_on.length > 0
          ? task.depends_on.join(', ')
          : t('playbookFile.none')
      lines.push(
        `## ${task.id} — ${task.title} (\`${task.priority}\` / \`${task.phase_group}\` · ${task.estimated_effort})`
      )
      lines.push(`- **${t('playbookFile.dependencies')}:** ${deps}`)
      lines.push(`- **${t('playbookFile.description')}:** ${task.description}`)
      if (Array.isArray(task.acceptance_criteria) && task.acceptance_criteria.length > 0) {
        lines.push(`- **${t('playbookFile.acceptanceCriteria')}:**`)
        for (const c of task.acceptance_criteria) lines.push(`  - [ ] ${c}`)
      }
      lines.push('')
    }
    files.push({
      filename: 'TASK_LIST.md',
      label: t('playbookFile.tasksLabel'),
      content: lines.join('\n').trim() + '\n',
    })
  }

  const checklists: any[] = Array.isArray(payload.checklists) ? payload.checklists : []
  if (checklists.length > 0) {
    const lines = [`# ${t('playbookFile.checklistTitle')}`, '']
    for (const g of checklists) {
      lines.push(`## ${g.name}`)
      lines.push('')
      for (const item of Array.isArray(g.items) ? g.items : []) {
        lines.push(`- [ ] ${item}`)
      }
      lines.push('')
    }
    files.push({
      filename: 'CHECKLIST.md',
      label: t('playbookFile.checklistLabel'),
      content: lines.join('\n').trim() + '\n',
    })
  }

  const tech: any[] = Array.isArray(payload.tech_stack) ? payload.tech_stack : []
  if (tech.length > 0) {
    const lines = [
      `# ${t('playbookFile.techStackTitle')}`,
      '',
      `| ${t('playbookFile.colTech')} | ${t('playbookFile.colCategory')} | ${t('playbookFile.colPurpose')} | ${t('playbookFile.colConstraint')} | ${t('playbookFile.colRationale')} |`,
      '| --- | --- | --- | --- | --- |',
    ]
    for (const item of tech) {
      const vals = [
        item.name,
        item.category,
        item.purpose,
        item.version_or_constraint,
        item.rationale,
      ].map((v) => String(v ?? '').replace(/\|/g, '/'))
      lines.push(`| ${vals.join(' | ')} |`)
    }
    files.push({
      filename: 'TECH_STACK.md',
      label: t('playbookFile.techLabel'),
      content: lines.join('\n').trim() + '\n',
    })
  }

  const workflows: any[] = Array.isArray(payload.project_workflows) ? payload.project_workflows : []
  if (workflows.length > 0) {
    const lines = [`# ${t('playbookFile.workflowsTitle')}`, '']
    for (const wf of workflows) {
      lines.push(`## ${wf.id} — ${wf.title}`)
      lines.push(`- **${t('playbookFile.whenLabel')}:** ${wf.when_to_use}`)
      lines.push('')
      const steps = Array.isArray(wf.steps) ? wf.steps : []
      steps.forEach((s: string, i: number) => lines.push(`${i + 1}. ${s}`))
      lines.push('')
    }
    files.push({
      filename: 'WORKFLOWS.md',
      label: t('playbookFile.workflowsLabel'),
      content: lines.join('\n').trim() + '\n',
    })
  }

  const rules: any[] = Array.isArray(payload.project_rules) ? payload.project_rules : []
  if (rules.length > 0) {
    const lines = [`# ${t('playbookFile.rulesTitle')}`, '']
    for (const r of rules) {
      lines.push(`## ${r.id} — ${r.title}`)
      lines.push(`- **${t('playbookFile.ruleLabel')}:** ${r.rule}`)
      lines.push(`- **${t('playbookFile.rationaleLabel')}:** ${r.rationale}`)
      lines.push(`- **${t('playbookFile.enforcementLabel')}:** ${r.enforcement}`)
      lines.push('')
    }
    files.push({
      filename: 'PROJECT_RULES.md',
      label: t('playbookFile.rulesLabel'),
      content: lines.join('\n').trim() + '\n',
    })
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
      `**${t('playbookFile.triggerLabel')}:** ${sk.trigger_when ?? '-'}`,
      '',
      ...(Array.isArray(sk.key_instructions)
        ? sk.key_instructions.map((i: string) => `- ${i}`)
        : []),
    ].join('\n')
    files.push({
      filename: `.agents/skills/${slug}/SKILL.md`,
      label: sk.name ?? slug,
      content: (draft || fallback) + '\n',
    })
  }

  return files
}
