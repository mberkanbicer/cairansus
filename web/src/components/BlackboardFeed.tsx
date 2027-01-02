import { useEffect, useState } from 'react'
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Columns3,
  Cpu,
  Filter,
  MessagesSquare,
  MessageSquareText,
  Radar,
  RotateCw,
  Search,
  User,
  X,
} from 'lucide-react'
import type {
  AgentTelemetry,
  BlackboardEntry,
  LiveAgentState,
  PhaseTelemetry,
  PrescanSummary,
  SessionDetail,
  UsageMetrics,
  UserNote,
} from '../types'
import { api, getAgentColor } from '../api'
import { useI18n } from '../i18n'
import { LiveProgressPanel } from './LiveProgressPanel'
import { MarkdownView } from './LazyMarkdownView'

interface BlackboardFeedProps {
  detail: SessionDetail
  liveAgents: LiveAgentState[]
  selectedItemId?: string | null
  onClearItemFilter?: () => void
  onSelectAlternative?: (topicId: string, label: string, description: string) => Promise<void>
  onRetryEntry?: (entryId: number) => Promise<void>
  onToggleSessionMember?: (codename: string) => Promise<void>
}

function entryMatchesItemId(entry: BlackboardEntry, itemId: string): boolean {
  const payload = entry.payload
  if (!payload) return false
  const needle = itemId.toLowerCase()
  const matchId = (val: unknown) => typeof val === 'string' && val.toLowerCase() === needle
  const listKeys = [
    'findings',
    'updated_findings',
    'newly_discovered_findings',
    'steps',
    'updated_steps',
    'missing_steps',
    'task_list',
    'updated_task_list',
    'missing_tasks',
    'project_workflows',
    'updated_workflows',
    'project_rules',
    'updated_rules',
    'missing_rules',
    'recommended_skills',
    'updated_skills',
    'missing_skills',
  ]
  for (const key of listKeys) {
    const arr = payload[key]
    if (Array.isArray(arr) && arr.some((x: any) => matchId(x?.id))) return true
  }
  if (
    Array.isArray(payload.critiques) &&
    payload.critiques.some(
      (c: any) =>
        matchId(c?.target_finding_id) ||
        matchId(c?.target_step_id) ||
        matchId(c?.target_item_id)
    )
  ) {
    return true
  }
  if (
    Array.isArray(payload.responses) &&
    payload.responses.some(
      (r: any) =>
        matchId(r?.finding_id) ||
        matchId(r?.step_id) ||
        matchId(r?.item_id)
    )
  ) {
    return true
  }
  if (
    Array.isArray(payload.resolutions) &&
    payload.resolutions.some((res: any) => matchId(res?.topic_id))
  ) {
    return true
  }
  return false
}

const NON_RETRYABLE_ROUND_TYPES = new Set([
  'synthesis',
  'report_signoff',
  'plan_signoff',
  'playbook_signoff',
])

type TranslateFn = (key: string, params?: Record<string, string | number>) => string

function labelCategory(cat: string, t: TranslateFn): string {
  const key = `feed.cat.${cat}`
  const val = t(key)
  return val !== key ? val : cat
}

function labelLeadKind(kind: string, t: TranslateFn): string {
  const key = `feed.lead.${kind}`
  const val = t(key)
  return val !== key ? val : kind
}

function labelRoundType(rtype: string, t: TranslateFn): string {
  const key = `feed.round.${rtype}`
  const val = t(key)
  return val !== key ? val : rtype
}

function formatTokens(n: number | null | undefined): string {
  if (!n || n <= 0) return '0'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`
  return String(n)
}

function formatDuration(seconds: number | null | undefined, t: TranslateFn): string {
  const s = Math.max(0, Math.round(seconds ?? 0))
  const uS = t('feed.unitS')
  const uM = t('feed.unitM')
  const uH = t('feed.unitH')
  if (s < 60) return `${s}${uS}`
  const mins = Math.floor(s / 60)
  const rem = s % 60
  if (mins < 60) return `${mins}${uM} ${String(rem).padStart(2, '0')}${uS}`
  const hrs = Math.floor(mins / 60)
  const remMins = mins % 60
  return `${hrs}${uH} ${String(remMins).padStart(2, '0')}${uM}`
}

function formatTime(iso: string, locale: string): string {
  try {
    return new Date(iso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ''
  }
}

function severityBadge(sev: string): string {
  switch (sev) {
    case 'critical':
      return 'bg-[#fae8e8] text-[#9c2f2f] border-[#c64545]/35'
    case 'high':
      return 'bg-[#f7e9e3] text-[#9e4c32] border-[#cc785c]/35'
    case 'medium':
      return 'bg-[#f6ead9] text-[#7c4d14] border-[#d4a017]/40'
    case 'low':
      return 'bg-[#e5f1ee] text-[#1f5c51] border-[#2d7a6c]/30'
    default:
      return 'bg-[#efe9de] text-[#3d3d3a] border-[#e6dfd8]'
  }
}

function stanceBadge(stance: string): string {
  switch (stance) {
    case 'AGREE':
    case 'ACCEPTED':
      return 'bg-[#e6f3e9] text-[#286336]'
    case 'PARTIALLY_AGREE':
    case 'REVISED':
    case 'SUGGEST_REVISION':
      return 'bg-[#f6ead9] text-[#7c4d14]'
    case 'DEFENDED_WITH_EVIDENCE':
      return 'bg-[#e5f1ee] text-[#1f5c51]'
    case 'DISAGREE':
      return 'bg-[#fae8e8] text-[#9c2f2f]'
    default:
      return 'bg-[#efe9de] text-[#3d3d3a]'
  }
}

function entryToChatMarkdown(entry: BlackboardEntry, t: TranslateFn): string {
  const payload = entry.payload
  if (!entry.success || !payload) {
    return `**${t('feed.errorPrefix')}:** ${entry.error ?? t('feed.unknownError')}`
  }

  if (entry.round_type === 'synthesis') {
    return String(payload.executive_summary ?? payload.summary ?? t('feed.synthesisDraftReady'))
  }

  const parts: string[] = []
  if (payload.summary) {
    parts.push(String(payload.summary))
  }

  if (Array.isArray(payload.findings) && payload.findings.length > 0) {
    parts.push(
      payload.findings
        .map((f: any) => {
          const ev = Array.isArray(f.evidence) && f.evidence.length > 0
            ? ` (${f.evidence.map((e: any) => `\`${e.file_path}:${e.line_range}\``).join(', ')})`
            : ''
          const catLabel = labelCategory(f.category, t)
          const extra = [
            f.root_cause ? `\n  - *${t('feed.rootCause')}:* ${f.root_cause}` : '',
            f.suggested_fix ? `\n  - *${t('feed.suggestedFix')}:* ${f.suggested_fix}` : '',
          ].join('')
          return `- **${f.id}** \`${f.severity}\` · \`${catLabel}\` — **${f.title}**: ${f.description}${ev}${extra}`
        })
        .join('\n')
    )
  }

  if (Array.isArray(payload.steps) && payload.steps.length > 0) {
    parts.push(
      payload.steps
        .map((s: any) => `${s.order}. **${s.id} — ${s.title}**: ${s.exact_changes}`)
        .join('\n')
    )
  }

  if (Array.isArray(payload.critiques) && payload.critiques.length > 0) {
    parts.push(
      payload.critiques
        .map((c: any) => {
          const id = c.target_finding_id ?? c.target_step_id ?? c.target_item_id
          const sug = c.suggested_change ? ` _${t('feed.suggestion')}: ${c.suggested_change}_` : ''
          return `- **@${c.target_agent}** (\`${id}\` · \`${c.stance}\`): ${c.rationale}${sug}`
        })
        .join('\n')
    )
  }

  if (Array.isArray(payload.responses) && payload.responses.length > 0) {
    parts.push(
      payload.responses
        .map((r: any) => {
          const id = r.finding_id ?? r.step_id ?? r.item_id
          return `- **@${r.from_agent}** (\`${id}\` · \`${r.resolution}\`): ${r.response}`
        })
        .join('\n')
    )
    parts.push(
      payload.ready_for_consensus
        ? t('feed.readyChat')
        : t('feed.openItemsChat', { count: payload.unresolved_items?.length ?? 0 })
    )
  }

  if (Array.isArray(payload.resolutions) && payload.resolutions.length > 0) {
    parts.push(
      payload.resolutions
        .map((res: any) => {
          const alts = Array.isArray(res.hybrid_alternatives)
            ? res.hybrid_alternatives
                .map(
                  (alt: any) =>
                    `  - ${
                      alt.recommended
                        ? `★ **${alt.label} (${t('feed.recommendedBadge')})**`
                        : `**${alt.label}**`
                    }: ${alt.description}`
                )
                .join('\n')
            : ''
          return `### ${res.topic_id} — ${res.topic_title}\n${res.conflicting_positions_summary}\n${alts}\n\n**${t('feed.recommendedSynthesis')}:** ${res.recommended_synthesis}`
        })
        .join('\n\n')
    )
    parts.push(
      payload.ready_for_consensus
        ? t('feed.hybridReadyChat')
        : t('feed.remainingBlockers', { count: payload.remaining_blockers?.length ?? 0 })
    )
  }

  if (entry.round_type === 'report_signoff' || entry.round_type === 'plan_signoff' || entry.round_type === 'playbook_signoff') {
    const approved = Boolean(payload.approved)
    parts.push(approved ? t('feed.approvedChat') : t('feed.revisionReqChat'))
    if (Array.isArray(payload.revision_requests) && payload.revision_requests.length > 0) {
      parts.push(payload.revision_requests.map((r: string) => `- ${r}`).join('\n'))
    }
    if (
      Array.isArray(payload.praise_or_confirmed_points) &&
      payload.praise_or_confirmed_points.length > 0
    ) {
      parts.push(
        `**${t('feed.confirmedPoints')}:**\n` +
          payload.praise_or_confirmed_points.map((p: string) => `- ${p}`).join('\n')
      )
    }
  }

  const playbookTasks = payload.task_list ?? payload.updated_task_list ?? payload.missing_tasks
  if (Array.isArray(playbookTasks) && playbookTasks.length > 0) {
    parts.push(
      `**${t('feed.tasksHeading')}:**\n` +
        playbookTasks
          .map((item: any) => `- **${item.id}** \`${item.priority}\` — **${item.title}**: ${item.description}`)
          .join('\n')
    )
  }

  const playbookRules = payload.project_rules ?? payload.updated_rules ?? payload.missing_rules
  if (Array.isArray(playbookRules) && playbookRules.length > 0) {
    parts.push(
      `**${t('feed.rulesHeading')}:**\n` +
        playbookRules.map((r: any) => `- **${r.id}** — **${r.title}**: ${r.rule}`).join('\n')
    )
  }

  const playbookSkills = payload.recommended_skills ?? payload.updated_skills ?? payload.missing_skills
  if (Array.isArray(playbookSkills) && playbookSkills.length > 0) {
    parts.push(
      `**${t('feed.skillsHeading')}:**\n` +
        playbookSkills.map((sk: any) => `- **${sk.id}** (\`${sk.slug}\`) — **${sk.name}**: ${sk.purpose}`).join('\n')
    )
  }

  const playbookWorkflows = payload.project_workflows ?? payload.updated_workflows
  if (Array.isArray(playbookWorkflows) && playbookWorkflows.length > 0) {
    parts.push(
      `**${t('feed.workflowsHeading')}:**\n` +
        playbookWorkflows.map((wf: any) => `- **${wf.id}** — **${wf.title}** (${wf.when_to_use ?? '-'})`).join('\n')
    )
  }

  const playbookTech = payload.tech_stack ?? payload.updated_tech_stack
  if (Array.isArray(playbookTech) && playbookTech.length > 0) {
    parts.push(
      `**${t('feed.techHeading')}:**\n` +
        playbookTech.map((item: any) => `- **${item.name}** (\`${item.category}\`): ${item.purpose}`).join('\n')
    )
  }

  const playbookChecklists = payload.checklists ?? payload.updated_checklists
  if (Array.isArray(playbookChecklists) && playbookChecklists.length > 0) {
    parts.push(
      `**${t('feed.checklistsHeading')}:**\n` +
        playbookChecklists
          .map((g: any) => `- **${g.name}** (${Array.isArray(g.items) ? g.items.length : 0} ${t('feed.itemsUnit')})`)
          .join('\n')
    )
  }

  return parts.join('\n\n') || t('feed.emptyResponse')
}

function UsagePill({ usage }: { usage: UsageMetrics | null | undefined }) {
  const { t } = useI18n()
  if (!usage) return null
  const fillPct = usage.context_fill_pct
  return (
    <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
      <span
        className="rounded border border-[#e6dfd8] bg-[#f5f0e8] px-1.5 py-0.5 text-[#3d3d3a]"
        title={t('feed.usageTooltip', {
          input: usage.input_tokens,
          output: usage.output_tokens,
          cache: usage.cache_read_tokens,
          thinking: usage.thinking_tokens,
        })}
      >
        {formatTokens(usage.total_tokens)} tok
      </span>
      {fillPct !== null && (
        <span
          className={`rounded border px-1.5 py-0.5 ${
            fillPct >= 80
              ? 'border-[#c64545]/30 bg-[#fae8e8] text-[#9c2f2f]'
              : fillPct >= 50
              ? 'border-[#d4a017]/35 bg-[#f6ead9] text-[#7c4d14]'
              : 'border-[#5db872]/35 bg-[#e6f3e9] text-[#286336]'
          }`}
          title={
            usage.context_window
              ? t('feed.contextWindowTip', { window: formatTokens(usage.context_window) })
              : undefined
          }
        >
          ctx %{fillPct.toFixed(1)}
        </span>
      )}
      {usage.thinking_tokens > 0 && (
        <span className="rounded border border-[#e8a55a]/35 bg-[#f6ead9] px-1.5 py-0.5 text-[#7c4d14]">
          {t('feed.thinkingShort')} {formatTokens(usage.thinking_tokens)}
        </span>
      )}
      {usage.compacted && (
        <span className="rounded border border-[#cc785c]/40 bg-[#f7e9e3] px-1.5 py-0.5 font-medium text-[#8c432b]">
          Compact ({usage.compaction_count})
        </span>
      )}
    </div>
  )
}

function TelemetryStrip({
  agents,
  totalTokens,
  totalCompactions,
  totalDurationSeconds,
  phases,
  isRunning,
  activePhase,
  liveAgents,
  teamCodenames,
}: {
  agents: AgentTelemetry[]
  totalTokens: number
  totalCompactions: number
  totalDurationSeconds: number
  phases: Record<string, PhaseTelemetry>
  isRunning: boolean
  activePhase: 'analysis' | 'planning' | 'playbook'
  liveAgents: LiveAgentState[]
  teamCodenames: string[]
}) {
  const { t } = useI18n()
  const [nowMs, setNowMs] = useState(() => Date.now())

  const earliestRunningStartMs = (() => {
    let min: number | null = null
    for (const ag of liveAgents) {
      if (ag.status === 'running' && ag.started_at) {
        const ms = Date.parse(ag.started_at)
        if (!Number.isNaN(ms) && (min === null || ms < min)) {
          min = ms
        }
      }
    }
    return min
  })()

  const hasLiveTick = isRunning && earliestRunningStartMs !== null

  useEffect(() => {
    if (!hasLiveTick) return
    setNowMs(Date.now())
    const id = window.setInterval(() => setNowMs(Date.now()), 1000)
    return () => window.clearInterval(id)
  }, [hasLiveTick, earliestRunningStartMs])

  const liveRoundSec = hasLiveTick ? Math.max(0, (nowMs - earliestRunningStartMs) / 1000) : 0
  const displayedTotalSec = totalDurationSeconds + liveRoundSec
  const phaseDefs: Array<{ key: 'analysis' | 'planning' | 'playbook'; label: string }> = [
    { key: 'analysis', label: t('feed.phase1') },
    { key: 'planning', label: t('feed.phase2') },
    { key: 'playbook', label: t('feed.phase3') },
  ]

  return (
    <div className="space-y-1.5 border-b border-[#e6dfd8] bg-[#f5f0e8]/70 px-4 py-2 text-[11px]">
      <div className="flex flex-wrap items-center gap-2.5">
        <div className="flex items-center gap-1.5 text-[#6c6a64]">
          <Cpu className="h-3.5 w-3.5 text-[#cc785c]" />
          <span className="font-mono font-medium text-[#141413]">{formatTokens(totalTokens)} tok</span>
          {totalCompactions > 0 ? (
            <span
              className="rounded-full border border-[#cc785c]/35 bg-[#f7e9e3] px-2 py-0.5 text-[10px] font-medium text-[#8c432b]"
              title={t('feed.compactTip')}
            >
              Compact: {totalCompactions}
            </span>
          ) : agents.some((a) => (a.latest_context_fill_pct ?? 0) >= 75) ? (
            <span
              className="rounded-full border border-[#d4a017]/40 bg-[#f6ead9] px-2 py-0.5 text-[10px] font-medium text-[#7c4d14]"
              title={t('feed.highContextTip')}
            >
              {t('feed.contextHigh')}
            </span>
          ) : (
            <span className="rounded-full border border-[#5db872]/35 bg-[#e6f3e9] px-2 py-0.5 text-[10px] font-medium text-[#286336]">
              {t('feed.fresh')}
            </span>
          )}
        </div>

        <div className="flex flex-1 flex-wrap items-center justify-end gap-2">
          {agents.map((ag) => {
            const color = getAgentColor(ag.codename, teamCodenames)
            const pct = ag.latest_context_fill_pct ?? 0
            return (
              <div
                key={ag.codename}
                className="flex min-w-[144px] items-center gap-2 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 py-1"
                title={t('feed.agentTelemetryTip', {
                  input: ag.input_tokens,
                  output: ag.output_tokens,
                  cache: ag.cache_read_tokens,
                  thinking: ag.thinking_tokens,
                  turns: ag.turns,
                })}
              >
                <span className={`h-2 w-2 shrink-0 rounded-full ${color.dot}`} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2 text-[10px]">
                    <span className="font-medium text-[#141413]">{ag.codename}</span>
                    <span className="font-mono text-[#6c6a64]">
                      {formatTokens(ag.total_tokens)}
                      {ag.latest_context_fill_pct !== null ? ` · %${pct.toFixed(1)}` : ''}
                    </span>
                  </div>
                  <div className="mt-0.5 h-1 w-full overflow-hidden rounded-full bg-[#e6dfd8]">
                    <div
                      className={`h-full transition-all ${
                        pct >= 80 ? 'bg-[#c64545]' : pct >= 50 ? 'bg-[#d4a017]' : color.bar
                      }`}
                      style={{ width: `${Math.min(100, Math.max(ag.total_tokens > 0 ? 4 : 0, pct))}%` }}
                    />
                  </div>
                </div>
                {ag.compaction_count > 0 && (
                  <span className="rounded bg-[#f7e9e3] px-1 text-[9px] font-medium text-[#8c432b]">
                    C{ag.compaction_count}
                  </span>
                )}
              </div>
            )
          })}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono ${
            hasLiveTick
              ? 'border-[#cc785c]/45 bg-[#f7e9e3] text-[#8c432b]'
              : 'border-[#e6dfd8] bg-[#faf9f5] text-[#252523]'
          }`}
          title={t('feed.totalDurationTip')}
        >
          {hasLiveTick ? (
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#cc785c]" />
          ) : (
            <Clock className="h-3 w-3 text-[#6c6a64]" />
          )}
          <span className="font-sans font-medium">{t('feed.total')}</span>
          <span>{formatDuration(displayedTotalSec, t)}</span>
        </span>

        {phaseDefs.map(({ key, label }) => {
          const pd = phases[key]
          const isActiveNow = hasLiveTick && activePhase === key
          const hasEntries = (pd?.entry_count ?? 0) > 0
          if (key !== 'analysis' && !hasEntries && !isActiveNow) return null
          const sec = (pd?.duration_seconds ?? 0) + (isActiveNow ? liveRoundSec : 0)
          const tok = pd?.total_tokens ?? 0
          return (
            <span
              key={key}
              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono ${
                isActiveNow
                  ? 'border-[#2d7a6c]/40 bg-[#e5f1ee] text-[#1f5c51]'
                  : 'border-[#e6dfd8] bg-[#faf9f5] text-[#3d3d3a]'
              }`}
              title={t('feed.phaseTelemetryTip', {
                label,
                duration: formatDuration(sec, t),
                tokens: formatTokens(tok),
                count: pd?.entry_count ?? 0,
              })}
            >
              {isActiveNow && (
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#2d7a6c]" />
              )}
              <span className="font-sans font-medium">{label}</span>
              <span>{formatDuration(sec, t)}</span>
              {tok > 0 && <span className="text-[#6c6a64]">· {formatTokens(tok)}</span>}
            </span>
          )
        })}
      </div>
    </div>
  )
}

function EntryCard({
  entry,
  teamCodenames,
  activeCodenames,
  onSelectAlternative,
  onRetryEntry,
  onToggleSessionMember,
}: {
  entry: BlackboardEntry
  teamCodenames: string[]
  activeCodenames: string[]
  onSelectAlternative?: (topicId: string, label: string, description: string) => Promise<void>
  onRetryEntry?: (entryId: number) => Promise<void>
  onToggleSessionMember?: (codename: string) => Promise<void>
}) {
  const { t } = useI18n()
  const [selectedAltKey, setSelectedAltKey] = useState<string | null>(null)
  const color = getAgentColor(entry.codename, teamCodenames)
  const payload = entry.payload
  const canRetry = Boolean(onRetryEntry) && !NON_RETRYABLE_ROUND_TYPES.has(entry.round_type)

  const handleChooseAlternative = async (topicId: string, label: string, description: string) => {
    if (!onSelectAlternative) return
    const key = `${topicId}:${label}`
    await onSelectAlternative(topicId, label, description)
    setSelectedAltKey(key)
    window.setTimeout(() => {
      setSelectedAltKey((prev) => (prev === key ? null : prev))
    }, 2000)
  }

  return (
    <article className={`rounded-xl border border-[#e6dfd8] border-l-[3px] ${color.accent} bg-[#fcfbf8] p-4 text-xs shadow-sm`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${color.badge}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${color.dot}`} />
            {entry.codename}
          </span>
          <span className="text-[11px] text-[#6c6a64]">
            {labelRoundType(entry.round_type, t)} ({t('sidebar.roundShort', { round: entry.round_number })})
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <UsagePill usage={entry.usage} />
          <span className="font-mono text-[10px] text-[#8e8b82]">
            {entry.duration_seconds.toFixed(1)}{t('feed.unitS')}
          </span>
        </div>
      </div>

      {!entry.success || !payload ? (
        <div className="flex flex-wrap items-start justify-between gap-2 rounded-lg border border-[#c64545]/30 bg-[#fae8e8] p-2.5 text-[#9c2f2f]">
          <div className="flex min-w-0 flex-1 items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span className="break-words">{entry.error ?? t('feed.unknownError')}</span>
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            {onToggleSessionMember &&
              activeCodenames.length > 1 &&
              activeCodenames.some((c) => c.toLowerCase() === entry.codename.toLowerCase()) && (
                <button
                  type="button"
                  onClick={() => onToggleSessionMember(entry.codename)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#b87324]/40 bg-[#f6ead9] px-2 py-1 text-[10px] font-medium text-[#7c4d14] hover:bg-[#efe0c8]"
                  title={t('feed.disableTitle')}
                >
                  {t('feed.disable')}
                </button>
              )}
            {canRetry && onRetryEntry && (
              <button
                type="button"
                onClick={() => onRetryEntry(entry.id)}
                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[#c64545]/40 bg-[#faf9f5] px-2 py-1 text-[10px] font-medium text-[#9c2f2f] hover:bg-white"
              >
                <RotateCw className="h-3 w-3" />
                {t('feed.retry')}
              </button>
            )}
          </div>
        </div>
      ) : entry.round_type === 'synthesis' ? (
        <MarkdownView
          content={String(payload.executive_summary ?? payload.summary ?? t('feed.synthesisDraftReady'))}
        />
      ) : (
        <div className="space-y-3">
          {payload.summary && <MarkdownView content={String(payload.summary)} />}

          {Array.isArray(payload.findings) && payload.findings.length > 0 && (
            <div className="space-y-2">
              {payload.findings.map((f: any) => (
                <div key={f.id} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[10px] font-semibold text-[#252523]">{f.id}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${severityBadge(f.severity)}`}>
                      {f.severity}
                    </span>
                    <span className="rounded-full bg-[#efe9de] px-2 py-0.5 text-[10px] text-[#6c6a64]">
                      {labelCategory(f.category, t)}
                    </span>
                    <span className="font-medium text-[#141413]">{f.title}</span>
                  </div>
                  <div className="mt-1.5">
                    <MarkdownView content={String(f.description)} className="text-[11px]" />
                  </div>
                  {(f.root_cause || f.suggested_fix) && (
                    <div className="mt-2 space-y-1 rounded-md border border-[#e6dfd8] bg-[#f5f0e8]/80 px-2.5 py-1.5 text-[11px]">
                      {f.root_cause && (
                        <p className="text-[#3d3d3a]">
                          <strong className="font-medium text-[#8c432b]">{t('feed.rootCause')}:</strong> {f.root_cause}
                        </p>
                      )}
                      {f.suggested_fix && (
                        <p className="text-[#3d3d3a]">
                          <strong className="font-medium text-[#1f5c51]">{t('feed.suggestedFix')}:</strong> {f.suggested_fix}
                        </p>
                      )}
                    </div>
                  )}
                  {Array.isArray(f.evidence) && f.evidence.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {f.evidence.map((ev: any, i: number) => (
                        <span
                          key={i}
                          className="rounded border border-[#e6dfd8] bg-[#efe9de] px-1.5 py-0.5 font-mono text-[10px] text-[#3d3d3a]"
                        >
                          {ev.file_path}:{ev.line_range}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}

          {Array.isArray(payload.steps) && payload.steps.length > 0 && (
            <div className="space-y-2">
              {payload.steps.map((s: any) => (
                <div key={s.id} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-3">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[10px] font-semibold text-[#9e4c32]">{s.id}</span>
                    <span className="font-medium text-[#141413]">{s.order}. {s.title}</span>
                  </div>
                  <div className="mt-1">
                    <MarkdownView content={String(s.exact_changes)} className="text-[11px]" />
                  </div>
                </div>
              ))}
            </div>
          )}

          {Array.isArray(payload.critiques) && payload.critiques.length > 0 && (
            <div className="space-y-2">
              {payload.critiques.map((c: any, idx: number) => (
                <div key={idx} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-medium text-[#141413]">→ @{c.target_agent}</span>
                    <span className="font-mono text-[10px] text-[#6c6a64]">
                      {c.target_finding_id ?? c.target_step_id ?? c.target_item_id}
                    </span>
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${stanceBadge(c.stance)}`}>
                      {c.stance}
                    </span>
                  </div>
                  <div className="mt-1.5">
                    <MarkdownView content={String(c.rationale)} className="text-[11px]" />
                  </div>
                  {c.suggested_change && (
                    <p className="mt-1 text-[11px] text-[#9e4c32]">{t('feed.suggestion')}: {c.suggested_change}</p>
                  )}
                </div>
              ))}
            </div>
          )}

          {Array.isArray(payload.responses) && payload.responses.length > 0 && (
            <div className="space-y-2">
              {payload.responses.map((r: any, idx: number) => (
                <div key={idx} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-medium text-[#141413]">{t('feed.replyTo', { agent: r.from_agent })}</span>
                    <span className="font-mono text-[10px] text-[#6c6a64]">
                      {r.finding_id ?? r.step_id ?? r.item_id}
                    </span>
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${stanceBadge(r.resolution)}`}>
                      {r.resolution}
                    </span>
                  </div>
                  <div className="mt-1.5">
                    <MarkdownView content={String(r.response)} className="text-[11px]" />
                  </div>
                </div>
              ))}
              <div className="flex items-center justify-between pt-1 text-[11px]">
                <span className={payload.ready_for_consensus ? 'font-medium text-[#286336]' : 'text-[#8c5718]'}>
                  {payload.ready_for_consensus ? t('feed.readyForConsensus') : t('feed.openItemsExist')}
                </span>
                {Array.isArray(payload.unresolved_items) && payload.unresolved_items.length > 0 && (
                  <span className="text-[#6c6a64]">
                    {t('feed.unresolvedCount', { count: payload.unresolved_items.length })}
                  </span>
                )}
              </div>
            </div>
          )}

          {(() => {
            const tasks = payload.task_list ?? payload.updated_task_list ?? payload.missing_tasks
            const rules = payload.project_rules ?? payload.updated_rules ?? payload.missing_rules
            const skills = payload.recommended_skills ?? payload.updated_skills ?? payload.missing_skills
            const workflows = payload.project_workflows ?? payload.updated_workflows
            const tech = payload.tech_stack ?? payload.updated_tech_stack
            const checklists = payload.checklists ?? payload.updated_checklists
            return (
              <>
                {Array.isArray(tasks) && tasks.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6c6a64]">
                      {t('feed.tasksHeading')} ({tasks.length})
                    </div>
                    {tasks.map((item: any) => (
                      <div key={item.id} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-2.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[10px] font-semibold text-[#8c5718]">{item.id}</span>
                          {item.priority && (
                            <span className={`rounded-full border px-1.5 py-0.5 text-[9px] font-medium ${severityBadge(item.priority)}`}>
                              {item.priority}
                            </span>
                          )}
                          <span className="font-medium text-[#141413]">{item.title}</span>
                        </div>
                        {item.description && (
                          <p className="mt-1 text-[11px] text-[#3d3d3a]">{item.description}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {Array.isArray(workflows) && workflows.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6c6a64]">
                      {t('feed.workflowsHeading')} ({workflows.length})
                    </div>
                    {workflows.map((wf: any) => (
                      <div key={wf.id} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-2.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[10px] font-semibold text-[#1f5c51]">{wf.id}</span>
                          <span className="font-medium text-[#141413]">{wf.title}</span>
                        </div>
                        {wf.when_to_use && (
                          <p className="mt-0.5 text-[10px] text-[#6c6a64]">{wf.when_to_use}</p>
                        )}
                        {Array.isArray(wf.steps) && wf.steps.length > 0 && (
                          <ol className="mt-1 list-decimal space-y-0.5 pl-4 text-[10px] text-[#3d3d3a]">
                            {wf.steps.map((s: string, i: number) => (
                              <li key={i}>{s}</li>
                            ))}
                          </ol>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {Array.isArray(rules) && rules.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6c6a64]">
                      {t('feed.rulesHeading')} ({rules.length})
                    </div>
                    {rules.map((r: any) => (
                      <div key={r.id} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-2.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[10px] font-semibold text-[#8c432b]">{r.id}</span>
                          <span className="font-medium text-[#141413]">{r.title}</span>
                        </div>
                        {r.rule && <p className="mt-1 text-[11px] text-[#3d3d3a]">{r.rule}</p>}
                      </div>
                    ))}
                  </div>
                )}

                {Array.isArray(skills) && skills.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6c6a64]">
                      {t('feed.skillsHeading')} ({skills.length})
                    </div>
                    {skills.map((sk: any) => (
                      <div key={sk.id} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-2.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-[10px] font-semibold text-[#2d7a6c]">{sk.id}</span>
                          <span className="rounded bg-[#efe9de] px-1.5 py-0.5 font-mono text-[9px] text-[#3d3d3a]">
                            {sk.slug}
                          </span>
                          <span className="font-medium text-[#141413]">{sk.name}</span>
                        </div>
                        {sk.purpose && <p className="mt-1 text-[11px] text-[#3d3d3a]">{sk.purpose}</p>}
                      </div>
                    ))}
                  </div>
                )}

                {Array.isArray(tech) && tech.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6c6a64]">
                      {t('feed.techHeading')} ({tech.length})
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {tech.map((item: any, i: number) => (
                        <span
                          key={`${item.name}-${i}`}
                          title={item.purpose}
                          className="rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2 py-1 text-[10px] text-[#252523]"
                        >
                          <strong className="font-medium">{item.name}</strong>
                          {item.version_or_constraint ? ` (${item.version_or_constraint})` : ''}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {Array.isArray(checklists) && checklists.length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#6c6a64]">
                      {t('feed.checklistsHeading')} ({checklists.length})
                    </div>
                    {checklists.map((g: any, i: number) => (
                      <div key={`${g.name}-${i}`} className="rounded-lg border border-[#ebe6df] bg-[#faf9f5] p-2.5">
                        <div className="font-medium text-[#141413]">{g.name}</div>
                        {Array.isArray(g.items) && g.items.length > 0 && (
                          <ul className="mt-1 space-y-0.5 text-[10px] text-[#3d3d3a]">
                            {g.items.map((it: string, j: number) => (
                              <li key={j}>☐ {it}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </>
            )
          })()}

          {(entry.round_type === 'report_signoff' ||
            entry.round_type === 'plan_signoff' ||
            entry.round_type === 'playbook_signoff') && (
            <div className="space-y-2">
              <div
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                  payload.approved
                    ? 'border-[#5db872]/40 bg-[#e6f3e9] text-[#286336]'
                    : 'border-[#cc785c]/40 bg-[#f7e9e3] text-[#8c432b]'
                }`}
              >
                {payload.approved ? t('feed.approvedBadge') : t('feed.revisionRequestedBadge')}
              </div>
              {Array.isArray(payload.revision_requests) && payload.revision_requests.length > 0 && (
                <ul className="list-disc space-y-1 pl-5 text-[11px] text-[#8c432b]">
                  {payload.revision_requests.map((req: string, i: number) => (
                    <li key={i}>{req}</li>
                  ))}
                </ul>
              )}
              {Array.isArray(payload.praise_or_confirmed_points) &&
                payload.praise_or_confirmed_points.length > 0 && (
                  <ul className="list-disc space-y-1 pl-5 text-[11px] text-[#286336]">
                    {payload.praise_or_confirmed_points.map((pt: string, i: number) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                )}
            </div>
          )}

          {Array.isArray(payload.resolutions) && payload.resolutions.length > 0 && (
            <div className="space-y-2.5">
              {payload.resolutions.map((res: any, idx: number) => (
                <div key={idx} className="rounded-xl border border-[#e8a55a]/50 bg-[#faf9f5] p-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono text-[10px] font-semibold text-[#8c5718]">
                      {res.topic_id}
                    </span>
                    <span className="font-medium text-[#141413]">{res.topic_title}</span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#6c6a64]">{res.conflicting_positions_summary}</p>
                  {Array.isArray(res.hybrid_alternatives) && (
                    <div className="mt-2 space-y-1.5">
                      {res.hybrid_alternatives.map((alt: any, aIdx: number) => (
                        <div
                          key={aIdx}
                          className={`rounded-lg border p-2.5 text-[11px] ${
                            alt.recommended
                              ? 'border-[#5db872]/50 bg-[#e6f3e9]/60'
                              : 'border-[#e6dfd8] bg-[#f5f0e8]'
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="font-semibold text-[#141413]">
                              {alt.recommended ? '★ ' : ''}{alt.label}
                              {alt.recommended && (
                                <span className="ml-1.5 rounded-full bg-[#3d8b4f] px-1.5 py-0.5 text-[9px] font-medium text-white">
                                  {t('feed.recommendedBadge')}
                                </span>
                              )}
                            </div>
                            {onSelectAlternative && (
                              <button
                                type="button"
                                onClick={() =>
                                  handleChooseAlternative(
                                    String(res.topic_id),
                                    String(alt.label),
                                    String(alt.description)
                                  )
                                }
                                className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-medium transition ${
                                  selectedAltKey === `${res.topic_id}:${alt.label}`
                                    ? 'border-[#5db872]/50 bg-[#e6f3e9] text-[#286336]'
                                    : 'border-[#cc785c]/40 bg-[#faf9f5] text-[#8c432b] hover:bg-[#f7e9e3]'
                                }`}
                              >
                                {selectedAltKey === `${res.topic_id}:${alt.label}` ? (
                                  <>
                                    <Check className="h-3 w-3" /> {t('feed.chosen')}
                                  </>
                                ) : (
                                  t('feed.chooseAlternative')
                                )}
                              </button>
                            )}
                          </div>
                          <p className="mt-0.5 text-[#3d3d3a]">{alt.description}</p>
                          {Array.isArray(alt.pros) && alt.pros.length > 0 && (
                            <p className="mt-1 text-[10px] text-[#286336]">
                              + {alt.pros.join(' · ')}
                            </p>
                          )}
                          {Array.isArray(alt.cons) && alt.cons.length > 0 && (
                            <p className="text-[10px] text-[#9c2f2f]">
                              − {alt.cons.join(' · ')}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                  <div className="mt-2 rounded-lg border border-[#cc785c]/30 bg-[#f7e9e3] px-2.5 py-1.5 text-[11px] text-[#7a3722]">
                    <strong>{t('feed.recommendedSynthesis')}:</strong> {res.recommended_synthesis}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </article>
  )
}

function ChatTimeline({
  entries,
  notes,
  teamCodenames,
  activeCodenames,
  onRetryEntry,
  onToggleSessionMember,
}: {
  entries: BlackboardEntry[]
  notes: UserNote[]
  teamCodenames: string[]
  activeCodenames: string[]
  onRetryEntry?: (entryId: number) => Promise<void>
  onToggleSessionMember?: (codename: string) => Promise<void>
}) {
  const { locale, t } = useI18n()
  type ChatItem =
    | { kind: 'entry'; created_at: string; entry: BlackboardEntry }
    | { kind: 'note'; created_at: string; note: UserNote }

  const items: ChatItem[] = [
    ...entries.map((entry) => ({ kind: 'entry' as const, created_at: entry.created_at, entry })),
    ...notes.map((note) => ({ kind: 'note' as const, created_at: note.created_at, note })),
  ].sort((a, b) => a.created_at.localeCompare(b.created_at))

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      {items.map((item) => {
        if (item.kind === 'note') {
          return (
            <div key={`note-${item.note.id}`} className="flex items-start justify-end gap-3">
              <div className="max-w-[82%] rounded-2xl rounded-tr-sm border border-[#cc785c]/35 bg-[#f7e9e3] px-4 py-3 text-xs">
                <div className="mb-1 flex items-center justify-between gap-3 text-[10px]">
                  <span className="font-semibold text-[#8c432b]">{t('feed.youSteering')}</span>
                  <span className="text-[#8e8b82]">{formatTime(item.note.created_at, locale)}</span>
                </div>
                <MarkdownView content={item.note.content} />
              </div>
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#cc785c] text-white">
                <User className="h-4 w-4" />
              </div>
            </div>
          )
        }

        const entry = item.entry
        const color = getAgentColor(entry.codename, teamCodenames)
        const canRetry = Boolean(onRetryEntry) && !NON_RETRYABLE_ROUND_TYPES.has(entry.round_type)
        return (
          <div key={`entry-${entry.id}`} className="flex items-start gap-3">
            <div
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border font-serif text-sm font-medium ${color.badge}`}
            >
              {entry.codename.slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1 rounded-2xl rounded-tl-sm border border-[#e6dfd8] bg-[#fcfbf8] px-4 py-3 text-xs shadow-sm">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-[#ebe6df] pb-1.5">
                <div className="flex items-center gap-2">
                  <span className={`font-semibold ${color.text}`}>{entry.codename}</span>
                  <span className="rounded-full bg-[#efe9de] px-2 py-0.5 text-[10px] text-[#6c6a64]">
                    {t('sidebar.roundShort', { round: entry.round_number })} · {labelRoundType(entry.round_type, t)}
                  </span>
                  <span className="font-mono text-[10px] text-[#8e8b82]">
                    {formatTime(entry.created_at, locale)}
                  </span>
                </div>
                <UsagePill usage={entry.usage} />
              </div>
              <MarkdownView content={entryToChatMarkdown(entry, t)} />
              {!entry.success && (canRetry || onToggleSessionMember) && (
                <div className="mt-2 flex justify-end gap-1.5">
                  {onToggleSessionMember &&
                    activeCodenames.length > 1 &&
                    activeCodenames.some((c) => c.toLowerCase() === entry.codename.toLowerCase()) && (
                      <button
                        type="button"
                        onClick={() => onToggleSessionMember(entry.codename)}
                        className="inline-flex items-center gap-1 rounded-md border border-[#b87324]/40 bg-[#f6ead9] px-2.5 py-1 text-[10px] font-medium text-[#7c4d14] hover:bg-[#efe0c8]"
                        title={t('feed.disableTitle')}
                      >
                        {t('feed.disable')}
                      </button>
                    )}
                  {canRetry && onRetryEntry && (
                    <button
                      type="button"
                      onClick={() => onRetryEntry(entry.id)}
                      className="inline-flex items-center gap-1 rounded-md border border-[#c64545]/40 bg-[#fae8e8] px-2.5 py-1 text-[10px] font-medium text-[#9c2f2f] hover:bg-[#f5d5d5]"
                    >
                      <RotateCw className="h-3 w-3" />
                      {t('feed.retry')}
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function BlackboardFeed({
  detail,
  liveAgents,
  selectedItemId = null,
  onClearItemFilter,
  onSelectAlternative,
  onRetryEntry,
  onToggleSessionMember,
}: BlackboardFeedProps) {
  const { t } = useI18n()
  const [phaseFilter, setPhaseFilter] = useState<'analysis' | 'planning' | 'playbook'>(
    detail.session.phase
  )
  const [viewMode, setViewMode] = useState<'chat' | 'timeline' | 'columns'>('chat')
  const [agentFilter, setAgentFilter] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [prescan, setPrescan] = useState<PrescanSummary | null>(null)
  const [prescanOpen, setPrescanOpen] = useState(false)

  useEffect(() => {
    setPhaseFilter(detail.session.phase)
  }, [detail.session.id, detail.session.phase])

  useEffect(() => {
    setAgentFilter(null)
    setSearchQuery('')
  }, [detail.session.id])

  useEffect(() => {
    let cancelled = false
    setPrescan(null)
    setPrescanOpen(false)
    api
      .getSessionPrescan(detail.session.id)
      .then((res) => {
        if (!cancelled) setPrescan(res.prescan)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [detail.session.id])

  const activeCodenames = detail.session.team
    .filter((m) => m.enabled !== false)
    .map((m) => m.codename)
  const effectiveCodenames =
    activeCodenames.length > 0 ? activeCodenames : detail.session.team.map((m) => m.codename)
  const phaseEntries = detail.entries.filter((e) => e.phase === phaseFilter)
  const displayCodenames = (() => {
    const out: string[] = []
    for (const m of detail.session.team) {
      if (m.enabled !== false || phaseEntries.some((e) => e.codename === m.codename)) {
        if (!out.includes(m.codename)) out.push(m.codename)
      }
    }
    for (const e of phaseEntries) {
      if (!out.includes(e.codename)) out.push(e.codename)
    }
    return out.length > 0 ? out : effectiveCodenames
  })()
  const colorRoster = detail.session.team.map((m) => m.codename)
  const colGridClass =
    displayCodenames.length <= 1
      ? 'grid grid-cols-1 gap-4'
      : displayCodenames.length === 2
      ? 'grid grid-cols-1 gap-4 xl:grid-cols-2'
      : 'grid grid-cols-1 gap-4 xl:grid-cols-3'
  const isRunning = detail.is_running
  const trimmedSearch = searchQuery.trim().toLowerCase()
  const entries = phaseEntries.filter((e) => {
    if (selectedItemId && !entryMatchesItemId(e, selectedItemId)) return false
    if (agentFilter && e.codename !== agentFilter) return false
    if (trimmedSearch) {
      const hay = `${e.codename} ${e.round_type} ${e.error ?? ''} ${JSON.stringify(e.payload ?? {})}`.toLowerCase()
      if (!hay.includes(trimmedSearch)) return false
    }
    return true
  })
  const notes =
    selectedItemId || agentFilter || trimmedSearch
      ? detail.user_notes.filter(
          (n) =>
            n.phase === phaseFilter &&
            !selectedItemId &&
            !agentFilter &&
            trimmedSearch.length > 0 &&
            n.content.toLowerCase().includes(trimmedSearch)
        )
      : detail.user_notes.filter((n) => n.phase === phaseFilter)
  const round1Type =
    phaseFilter === 'analysis'
      ? 'blind_review'
      : phaseFilter === 'planning'
      ? 'plan_blind'
      : 'playbook_blind'
  const round1Entries = entries.filter((e) => e.round_type === round1Type)

  const phaseSteps: Array<{
    key: 'analysis' | 'planning' | 'playbook'
    num: number
    label: string
    done: boolean
  }> = [
    { key: 'analysis', num: 1, label: t('feed.step1'), done: Boolean(detail.analysis_report) },
    { key: 'planning', num: 2, label: t('feed.step2'), done: Boolean(detail.implementation_plan) },
    { key: 'playbook', num: 3, label: t('feed.step3'), done: Boolean(detail.project_playbook) },
  ]

  return (
    <section className="flex h-full flex-col overflow-hidden bg-[#faf9f5]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e6dfd8] bg-[#faf9f5] px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-1">
          {phaseSteps.map((step, sIdx) => {
            const active = phaseFilter === step.key
            const runningNow = isRunning && detail.session.phase === step.key
            return (
              <div key={step.key} className="flex items-center gap-1">
                {sIdx > 0 && <span className="text-[10px] text-[#c4b7a6]">→</span>}
                <button
                  onClick={() => setPhaseFilter(step.key)}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                    active
                      ? 'border-[#cc785c]/40 bg-[#efe9de] text-[#141413]'
                      : 'border-transparent text-[#6c6a64] hover:bg-[#f5f0e8] hover:text-[#141413]'
                  }`}
                >
                  <span
                    className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[9px] font-semibold ${
                      step.done
                        ? 'bg-[#e6f3e9] text-[#286336]'
                        : runningNow
                        ? 'animate-pulse bg-[#f7e9e3] text-[#8c432b]'
                        : 'bg-[#e6dfd8] text-[#6c6a64]'
                    }`}
                  >
                    {step.done ? <Check className="h-2.5 w-2.5" /> : step.num}
                  </span>
                  <span>
                    {step.num}. {step.label}
                  </span>
                </button>
              </div>
            )
          })}
        </div>

        <div className="flex items-center gap-0.5 rounded-lg border border-[#e6dfd8] bg-[#f5f0e8] p-0.5">
          <button
            onClick={() => setViewMode('chat')}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium ${
              viewMode === 'chat' ? 'bg-[#faf9f5] text-[#141413] shadow-sm' : 'text-[#6c6a64]'
            }`}
          >
            <MessagesSquare className="h-3.5 w-3.5" />
            {t('feed.viewChat')}
          </button>
          <button
            onClick={() => setViewMode('columns')}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium ${
              viewMode === 'columns' ? 'bg-[#faf9f5] text-[#141413] shadow-sm' : 'text-[#6c6a64]'
            }`}
          >
            <Columns3 className="h-3.5 w-3.5" />
            {t('feed.viewColumns')}
          </button>
          <button
            onClick={() => setViewMode('timeline')}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11px] font-medium ${
              viewMode === 'timeline' ? 'bg-[#faf9f5] text-[#141413] shadow-sm' : 'text-[#6c6a64]'
            }`}
          >
            <MessageSquareText className="h-3.5 w-3.5" />
            {t('feed.viewCards')}
          </button>
        </div>
      </div>

      {(phaseEntries.length > 0 || agentFilter || searchQuery) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e6dfd8] bg-[#faf9f5] px-4 py-1.5 text-[11px]">
          <div className="flex flex-wrap items-center gap-1">
            <button
              type="button"
              onClick={() => setAgentFilter(null)}
              className={`rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition ${
                agentFilter === null
                  ? 'border-[#141413] bg-[#141413] text-[#faf9f5]'
                  : 'border-[#e6dfd8] bg-[#f5f0e8] text-[#3d3d3a] hover:bg-[#efe9de]'
              }`}
            >
              {t('feed.filterAll', { count: phaseEntries.length })}
            </button>
            {displayCodenames.map((cn) => {
              const color = getAgentColor(cn, colorRoster)
              const active = agentFilter === cn
              return (
                <button
                  key={cn}
                  type="button"
                  onClick={() => setAgentFilter((prev) => (prev === cn ? null : cn))}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-medium transition ${
                    active
                      ? `${color.badge} ring-1 ring-current`
                      : 'border-[#e6dfd8] bg-[#f5f0e8] text-[#3d3d3a] hover:bg-[#efe9de]'
                  }`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${color.dot}`} />
                  {cn}
                </button>
              )
            })}
          </div>
          <div className="relative min-w-[200px] max-w-xs flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-[#8e8b82]" />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={t('feed.searchPlaceholder')}
              className="h-7 w-full rounded-lg border border-[#e6dfd8] bg-[#fcfbf8] pl-7 pr-6 text-[11px] text-[#141413] outline-none placeholder:text-[#8e8b82] focus:border-[#cc785c]"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-[#8e8b82] hover:text-[#141413]"
                title={t('feed.clearSearch')}
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>
        </div>
      )}

      {detail.telemetry && (
        <TelemetryStrip
          agents={detail.telemetry.agents}
          totalTokens={detail.telemetry.total_tokens}
          totalCompactions={detail.telemetry.total_compactions}
          totalDurationSeconds={detail.telemetry.total_duration_seconds ?? 0}
          phases={detail.telemetry.phases ?? {}}
          isRunning={isRunning}
          activePhase={detail.session.phase}
          liveAgents={liveAgents}
          teamCodenames={colorRoster}
        />
      )}

      {prescan && (
        <div className="border-b border-[#e6dfd8] bg-[#faf9f5] px-4 py-1.5 text-[11px]">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => setPrescanOpen((o) => !o)}
              className="inline-flex items-center gap-1.5 font-medium text-[#3d3d3a] hover:text-[#141413]"
            >
              <Radar className="h-3.5 w-3.5 text-[#2d7a6c]" />
              <span>{t('feed.prescan')}</span>
              <span className="font-mono text-[10px] font-normal text-[#6c6a64]">
                {t('feed.prescanMeta', {
                  files: prescan.total_files,
                  plus: prescan.truncated ? '+' : '',
                  leads: prescan.leads.length,
                })}
              </span>
              {prescanOpen ? (
                <ChevronUp className="h-3.5 w-3.5 text-[#8e8b82]" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5 text-[#8e8b82]" />
              )}
            </button>
            <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
              {Object.entries(prescan.summary_counts)
                .filter(([, count]) => count > 0)
                .map(([kind, count]) => (
                  <span
                    key={kind}
                    className="rounded-full border border-[#e6dfd8] bg-[#f5f0e8] px-2 py-0.5 font-mono text-[#3d3d3a]"
                  >
                    {labelLeadKind(kind, t)}: {count}
                  </span>
                ))}
              {Object.entries(prescan.languages)
                .slice(0, 4)
                .map(([ext, count]) => (
                  <span
                    key={ext}
                    className="rounded bg-[#efe9de] px-1.5 py-0.5 font-mono text-[#6c6a64]"
                  >
                    {ext} {count}
                  </span>
                ))}
            </div>
          </div>
          {prescanOpen && (
            <div className="mt-2 max-h-40 space-y-1 overflow-y-auto rounded-lg border border-[#e6dfd8] bg-[#f5f0e8] p-2 font-mono text-[10px]">
              {prescan.leads.length === 0 ? (
                <p className="font-sans text-[11px] text-[#6c6a64]">
                  {t('feed.prescanNoLeads')}
                </p>
              ) : (
                prescan.leads.map((lead, i) => (
                  <div key={i} className="flex flex-wrap items-center gap-2 text-[#252523]">
                    <span className="rounded bg-[#faf9f5] px-1.5 py-0.5 text-[9px] font-medium text-[#8c432b]">
                      {labelLeadKind(lead.kind, t)}
                    </span>
                    <span className="text-[#1f5c51]">
                      {lead.file_path}:{lead.line}
                    </span>
                    <span className="truncate text-[#6c6a64]">{lead.snippet}</span>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {selectedItemId && (
        <div className="flex items-center justify-between gap-2 border-b border-[#cc785c]/30 bg-[#f7e9e3]/80 px-4 py-1.5 text-[11px] text-[#8c432b]">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <Filter className="h-3.5 w-3.5" />
            {t('feed.filterLabel')} <code className="rounded bg-[#faf9f5] px-1.5 py-0.5 font-mono text-[10px]">{selectedItemId}</code>
            <span className="font-normal text-[#9e4c32]">{t('feed.entriesCount', { count: entries.length })}</span>
          </span>
          {onClearItemFilter && (
            <button
              type="button"
              onClick={onClearItemFilter}
              className="inline-flex items-center gap-1 rounded border border-[#cc785c]/35 bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#8c432b]"
            >
              {t('feed.clear')} <X className="h-3 w-3" />
            </button>
          )}
        </div>
      )}

      <LiveProgressPanel
        agents={liveAgents}
        teamCodenames={effectiveCodenames}
        isRunning={isRunning}
      />

      <div className="flex-1 overflow-y-auto p-5">
        {entries.length === 0 && notes.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center rounded-2xl border border-dashed border-[#d9cfc2] bg-[#f5f0e8]/50 p-10 text-center">
            <h3 className="font-serif text-2xl font-normal tracking-tight text-[#141413]">
              {t('feed.emptyTitle')}
            </h3>
            <p className="mt-2 max-w-md text-xs leading-relaxed text-[#6c6a64]">
              {phaseFilter === 'analysis'
                ? t('feed.emptyPhase1')
                : phaseFilter === 'planning'
                ? t('feed.emptyPhase2')
                : t('feed.emptyPhase3')}
            </p>
          </div>
        ) : viewMode === 'chat' ? (
          <ChatTimeline
            entries={entries}
            notes={notes}
            teamCodenames={colorRoster}
            activeCodenames={effectiveCodenames}
            onRetryEntry={onRetryEntry}
            onToggleSessionMember={onToggleSessionMember}
          />
        ) : viewMode === 'columns' ? (
          <div className={colGridClass}>
            {displayCodenames.map((cn) => {
              const matching = round1Entries.filter((e) => e.codename === cn)
              const entry =
                [...matching].reverse().find((e) => e.success) ??
                matching[matching.length - 1]
              const color = getAgentColor(cn, colorRoster)
              return (
                <div key={cn} className="space-y-2.5">
                  <div className={`flex items-center gap-2 rounded-lg border ${color.border} bg-[#f5f0e8] px-3 py-1.5 text-xs font-medium ${color.text}`}>
                    <span className={`h-2 w-2 rounded-full ${color.dot}`} />
                    {cn}
                  </div>
                  {entry ? (
                    <EntryCard
                      entry={entry}
                      teamCodenames={colorRoster}
                      activeCodenames={effectiveCodenames}
                      onSelectAlternative={onSelectAlternative}
                      onRetryEntry={onRetryEntry}
                      onToggleSessionMember={onToggleSessionMember}
                    />
                  ) : (
                    <div className="rounded-xl border border-dashed border-[#d9cfc2] p-6 text-center text-xs text-[#8e8b82]">
                      {t('feed.waiting')}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        ) : (
          <div className="mx-auto max-w-4xl space-y-3.5">
            {entries.map((entry) => (
              <EntryCard
                key={entry.id}
                entry={entry}
                teamCodenames={colorRoster}
                activeCodenames={effectiveCodenames}
                onSelectAlternative={onSelectAlternative}
                onRetryEntry={onRetryEntry}
                onToggleSessionMember={onToggleSessionMember}
              />
            ))}
          </div>
        )}
      </div>
    </section>
  )
}
