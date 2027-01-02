import { useEffect, useRef, useState } from 'react'
import {
  Archive,
  BookOpen,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  Eraser,
  FileText,
  GitBranch,
  GitMerge,
  ListChecks,
  Pause,
  Play,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  StepForward,
} from 'lucide-react'
import type { SessionComparison, SessionDetail } from '../types'
import { api } from '../api'
import { buildPlaybookFiles } from '../playbookFiles'
import { useI18n } from '../i18n'
import { MarkdownView } from './LazyMarkdownView'

type SessionAction =
  | 'start-analysis'
  | 'next-round'
  | 'synthesize-report'
  | 'start-planning'
  | 'synthesize-plan'
  | 'start-playbook'
  | 'synthesize-playbook'
  | 'resolve-disagreements'
  | 'stop'
  | 'pause'
  | 'resume'
  | 'restart'
  | 'restart-phase'
  | 'clear'

interface OutputPanelProps {
  detail: SessionDetail
  busy: boolean
  onAction: (action: SessionAction, scribeCodename?: string | null) => Promise<void>
  onStartPlanning: (
    answers: Array<{ question: string; answer: string }>,
    extraGuidance?: string
  ) => Promise<void>
  onAddNote: (content: string) => Promise<void>
  onToggleSessionMember?: (codename: string) => Promise<void>
}

function formatDurationShort(
  seconds: number | null | undefined,
  unitS: string,
  unitM: string,
  unitH: string
): string {
  const s = Math.max(0, Math.round(seconds ?? 0))
  if (s < 60) return `${s}${unitS}`
  const mins = Math.floor(s / 60)
  const rem = s % 60
  if (mins < 60) return `${mins}${unitM} ${String(rem).padStart(2, '0')}${unitS}`
  const hrs = Math.floor(mins / 60)
  const remMins = mins % 60
  return `${hrs}${unitH} ${String(remMins).padStart(2, '0')}${unitM}`
}

function formatTokensShort(n: number | null | undefined): string {
  if (!n || n <= 0) return '0'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`
  return String(n)
}

export function OutputPanel({
  detail,
  busy,
  onAction,
  onStartPlanning,
  onAddNote,
  onToggleSessionMember,
}: OutputPanelProps) {
  const { t } = useI18n()
  const [tab, setTab] = useState<'report' | 'plan' | 'playbook'>(
    detail.project_playbook ? 'playbook' : detail.implementation_plan ? 'plan' : 'report'
  )
  const [noteText, setNoteText] = useState('')
  const [sendingNote, setSendingNote] = useState(false)
  const [answers, setAnswers] = useState<Record<number, string>>({})
  const [extraGuidance, setExtraGuidance] = useState('')
  const [copiedKind, setCopiedKind] = useState<string | null>(null)
  const [playbookView, setPlaybookView] = useState<'files' | 'preview'>('files')
  const [selectedScribe, setSelectedScribe] = useState<string>('')
  const [comparison, setComparison] = useState<SessionComparison | null>(null)
  const [compareOpen, setCompareOpen] = useState(false)
  const prevPlanIdRef = useRef<number | null>(detail.implementation_plan?.id ?? null)
  const prevPlaybookIdRef = useRef<number | null>(detail.project_playbook?.id ?? null)

  useEffect(() => {
    setTab(detail.project_playbook ? 'playbook' : detail.implementation_plan ? 'plan' : 'report')
    setAnswers({})
    setExtraGuidance('')
    setCopiedKind(null)
    setSelectedScribe('')
    setCompareOpen(false)
    prevPlanIdRef.current = detail.implementation_plan?.id ?? null
    prevPlaybookIdRef.current = detail.project_playbook?.id ?? null
  }, [detail.session.id])

  useEffect(() => {
    let cancelled = false
    api
      .compareSession(detail.session.id)
      .then((res) => {
        if (!cancelled) setComparison(res)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [detail.session.id, detail.analysis_report?.id])

  useEffect(() => {
    if (!selectedScribe) return
    const stillActive = detail.session.team.some(
      (m) => m.enabled !== false && m.codename === selectedScribe
    )
    if (!stillActive) {
      setSelectedScribe('')
    }
  }, [detail.session.team, selectedScribe])

  useEffect(() => {
    const nextPlanId = detail.implementation_plan?.id ?? null
    if (prevPlanIdRef.current === null && nextPlanId !== null) {
      setTab('plan')
    }
    prevPlanIdRef.current = nextPlanId
  }, [detail.implementation_plan?.id])

  useEffect(() => {
    const nextPlaybookId = detail.project_playbook?.id ?? null
    if (prevPlaybookIdRef.current === null && nextPlaybookId !== null) {
      setTab('playbook')
    }
    prevPlaybookIdRef.current = nextPlaybookId
  }, [detail.project_playbook?.id])

  const handleCopyMarkdown = async (kind: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedKind(kind)
      window.setTimeout(() => {
        setCopiedKind((prev) => (prev === kind ? null : prev))
      }, 1800)
    } catch {
      // ignore clipboard errors in restricted contexts
    }
  }

  const handleDownloadFile = (filename: string, content: string) => {
    const baseName = filename.split('/').pop() || filename
    const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = baseName
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  }

  const handleNote = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!noteText.trim()) return
    setSendingNote(true)
    try {
      await onAddNote(noteText.trim())
      setNoteText('')
    } finally {
      setSendingNote(false)
    }
  }

  const running = busy || detail.is_running
  const paused = detail.is_paused
  const hasAnalysisEntries = detail.entries.some((e) => e.phase === 'analysis')
  const hasPlanningEntries = detail.entries.some((e) => e.phase === 'planning')
  const hasPlaybookEntries = detail.entries.some((e) => e.phase === 'playbook')
  const activePhase = detail.session.phase
  const activePhaseEntries = detail.entries.filter((e) => e.phase === activePhase)
  const activeTeamCount = detail.session.team.filter((m) => m.enabled !== false).length
  const blindType =
    activePhase === 'analysis'
      ? 'blind_review'
      : activePhase === 'planning'
      ? 'plan_blind'
      : 'playbook_blind'
  const critiqueType =
    activePhase === 'analysis'
      ? 'cross_critique'
      : activePhase === 'planning'
      ? 'plan_critique'
      : 'playbook_critique'
  const needsRound2 =
    activeTeamCount > 1 &&
    activePhaseEntries.some((e) => e.round_type === blindType && e.success && e.payload) &&
    !activePhaseEntries.some((e) => e.round_type === critiqueType && e.success && e.payload)
  const report = detail.analysis_report
  const plan = detail.implementation_plan
  const playbook = detail.project_playbook
  const openQuestions: string[] = Array.isArray(report?.payload?.open_questions)
    ? report!.payload.open_questions
    : []
  const activeMatrix =
    detail.session.phase === 'playbook'
      ? detail.consensus_matrix.playbook
      : detail.session.phase === 'planning'
      ? detail.consensus_matrix.planning
      : detail.consensus_matrix.analysis
  const hasDisagreements =
    (activeMatrix.total_items > 0 && activeMatrix.agreed_items < activeMatrix.total_items) ||
    (Array.isArray(report?.payload?.unresolved_disagreements) &&
      report!.payload.unresolved_disagreements.length > 0)

  const handleApproveAndPlan = async () => {
    const qaList = openQuestions
      .map((question, idx) => ({
        question,
        answer: (answers[idx] ?? '').trim(),
      }))
      .filter((item) => item.answer.length > 0)
    await onStartPlanning(qaList, extraGuidance.trim() || undefined)
    setAnswers({})
    setExtraGuidance('')
  }

  return (
    <aside className="flex h-full w-full flex-col border-l border-[#e6dfd8] bg-[#f5f0e8] lg:w-96 xl:w-[27rem]">
      <div className="flex border-b border-[#e6dfd8] bg-[#f5f0e8]">
        <button
          onClick={() => setTab('report')}
          className={`flex flex-1 items-center justify-center gap-1 border-b-2 px-2 py-3 text-[11px] font-medium ${
            tab === 'report'
              ? 'border-[#cc785c] bg-[#faf9f5] text-[#141413]'
              : 'border-transparent text-[#6c6a64]'
          }`}
        >
          <FileText className="h-3.5 w-3.5" />
          {t('output.tabReport')}
        </button>
        <button
          onClick={() => setTab('plan')}
          className={`flex flex-1 items-center justify-center gap-1 border-b-2 px-2 py-3 text-[11px] font-medium ${
            tab === 'plan'
              ? 'border-[#2d7a6c] bg-[#faf9f5] text-[#141413]'
              : 'border-transparent text-[#6c6a64]'
          }`}
        >
          <ListChecks className="h-3.5 w-3.5" />
          {t('output.tabPlan')}
        </button>
        <button
          onClick={() => setTab('playbook')}
          className={`flex flex-1 items-center justify-center gap-1 border-b-2 px-2 py-3 text-[11px] font-medium ${
            tab === 'playbook'
              ? 'border-[#b87324] bg-[#faf9f5] text-[#141413]'
              : 'border-transparent text-[#6c6a64]'
          }`}
        >
          <BookOpen className="h-3.5 w-3.5" />
          {t('output.tabPlaybook')}
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 text-xs">
        {tab === 'report' ? (
          report ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-medium text-[#286336]">
                    ✓ {t('output.reportReady', { count: report.payload.agreed_findings?.length ?? 0 })}
                  </span>
                  {(detail.telemetry?.phases?.analysis?.entry_count ?? 0) > 0 && (
                    <span className="rounded-full border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 font-mono text-[10px] text-[#6c6a64]">
                      {formatDurationShort(detail.telemetry.phases.analysis.duration_seconds, t('feed.unitS'), t('feed.unitM'), t('feed.unitH'))} · {formatTokensShort(detail.telemetry.phases.analysis.total_tokens)} tok
                    </span>
                  )}
                </div>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={() => handleCopyMarkdown('report', report.markdown)}
                    className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                  >
                    {copiedKind === 'report' ? (
                      <>
                        <Check className="h-3 w-3 text-[#286336]" /> {t('output.copied')}
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" /> {t('output.copy')}
                      </>
                    )}
                  </button>
                  <a
                    href={api.exportUrl(detail.session.id, 'analysis_report', 'md')}
                    className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                  >
                    <Download className="h-3 w-3" /> MD
                  </a>
                  <a
                    href={api.exportUrl(detail.session.id, 'analysis_report', 'json')}
                    className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                  >
                    <Download className="h-3 w-3" /> JSON
                  </a>
                </div>
              </div>
              <div className="rounded-xl border border-[#e6dfd8] bg-[#faf9f5] p-4 text-xs shadow-sm">
                <MarkdownView content={report.markdown} />
              </div>

              {openQuestions.length > 0 && !hasPlanningEntries && (
                <div className="space-y-2.5 rounded-xl border border-[#e8a55a]/50 bg-[#faf9f5] p-3.5">
                  <h3 className="font-serif text-base font-normal text-[#141413]">
                    {t('output.openQuestionsTitle')}
                  </h3>
                  <p className="text-[10px] text-[#6c6a64]">
                    {t('output.openQuestionsDesc')}
                  </p>
                  {openQuestions.map((q, idx) => (
                    <div key={idx} className="space-y-1">
                      <label className="block text-[11px] leading-snug text-[#252523]">
                        {idx + 1}. {q}
                      </label>
                      <input
                        value={answers[idx] ?? ''}
                        onChange={(e) =>
                          setAnswers((prev) => ({ ...prev, [idx]: e.target.value }))
                        }
                        placeholder={t('output.answerPlaceholder')}
                        className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#fcfbf8] px-2.5 text-[11px] text-[#141413] outline-none placeholder:text-[#8e8b82] focus:border-[#cc785c]"
                      />
                    </div>
                  ))}
                  <div className="space-y-1 pt-1">
                    <label className="block text-[10px] font-medium text-[#6c6a64]">
                      {t('output.extraGuidanceLabel')}
                    </label>
                    <input
                      value={extraGuidance}
                      onChange={(e) => setExtraGuidance(e.target.value)}
                      placeholder={t('output.extraGuidancePlaceholder')}
                      className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#fcfbf8] px-2.5 text-[11px] text-[#141413] outline-none placeholder:text-[#8e8b82] focus:border-[#2d7a6c]"
                    />
                  </div>
                </div>
              )}
            </div>
          ) : (
            <p className="rounded-xl border border-dashed border-[#d9cfc2] bg-[#faf9f5]/70 p-6 text-center leading-relaxed text-[#6c6a64]">
              {t('output.reportEmpty')}
            </p>
          )
        ) : tab === 'plan' ? (
          plan ? (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-medium text-[#286336]">
                    ✓ {t('output.planReady', { count: plan.payload.steps?.length ?? 0 })}
                  </span>
                  {(detail.telemetry?.phases?.planning?.entry_count ?? 0) > 0 && (
                    <span className="rounded-full border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 font-mono text-[10px] text-[#6c6a64]">
                      {formatDurationShort(detail.telemetry.phases.planning.duration_seconds, t('feed.unitS'), t('feed.unitM'), t('feed.unitH'))} · {formatTokensShort(detail.telemetry.phases.planning.total_tokens)} tok
                    </span>
                  )}
                </div>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={() => handleCopyMarkdown('plan', plan.markdown)}
                    className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                  >
                    {copiedKind === 'plan' ? (
                      <>
                        <Check className="h-3 w-3 text-[#286336]" /> {t('output.copied')}
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3" /> {t('output.copy')}
                      </>
                    )}
                  </button>
                  <a
                    href={api.exportUrl(detail.session.id, 'implementation_plan', 'md')}
                    className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                  >
                    <Download className="h-3 w-3" /> MD
                  </a>
                  <a
                    href={api.exportUrl(detail.session.id, 'implementation_plan', 'json')}
                    className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                  >
                    <Download className="h-3 w-3" /> JSON
                  </a>
                </div>
              </div>
              <div className="rounded-xl border border-[#e6dfd8] bg-[#faf9f5] p-4 text-xs shadow-sm">
                <MarkdownView content={plan.markdown} />
              </div>
            </div>
          ) : (
            <p className="rounded-xl border border-dashed border-[#d9cfc2] bg-[#faf9f5]/70 p-6 text-center leading-relaxed text-[#6c6a64]">
              {t('output.planEmpty')}
            </p>
          )
        ) : playbook ? (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-medium text-[#286336]">
                  ✓ {t('output.kitReady', {
                    tasks: playbook.payload.task_list?.length ?? 0,
                    skills: playbook.payload.recommended_skills?.length ?? 0,
                  })}
                </span>
                {(detail.telemetry?.phases?.playbook?.entry_count ?? 0) > 0 && (
                  <span className="rounded-full border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 font-mono text-[10px] text-[#6c6a64]">
                    {formatDurationShort(detail.telemetry.phases.playbook.duration_seconds, t('feed.unitS'), t('feed.unitM'), t('feed.unitH'))} · {formatTokensShort(detail.telemetry.phases.playbook.total_tokens)} tok
                  </span>
                )}
              </div>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => handleCopyMarkdown('playbook', playbook.markdown)}
                  className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                >
                  {copiedKind === 'playbook' ? (
                    <>
                      <Check className="h-3 w-3 text-[#286336]" /> {t('output.copied')}
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3" /> {t('output.copyAll')}
                    </>
                  )}
                </button>
                <a
                  href={api.exportUrl(detail.session.id, 'project_playbook', 'md')}
                  className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                >
                  <Download className="h-3 w-3" /> MD
                </a>
                <a
                  href={api.exportUrl(detail.session.id, 'project_playbook', 'json')}
                  className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
                >
                  <Download className="h-3 w-3" /> JSON
                </a>
              </div>
            </div>

            <div className="flex gap-1 rounded-lg border border-[#e6dfd8] bg-[#efe9de] p-0.5 text-[10px]">
              <button
                type="button"
                onClick={() => setPlaybookView('files')}
                className={`flex-1 rounded-md py-1 font-medium ${
                  playbookView === 'files' ? 'bg-[#faf9f5] text-[#141413] shadow-sm' : 'text-[#6c6a64]'
                }`}
              >
                {t('output.filesTab')}
              </button>
              <button
                type="button"
                onClick={() => setPlaybookView('preview')}
                className={`flex-1 rounded-md py-1 font-medium ${
                  playbookView === 'preview' ? 'bg-[#faf9f5] text-[#141413] shadow-sm' : 'text-[#6c6a64]'
                }`}
              >
                {t('output.previewTab')}
              </button>
            </div>

            {playbookView === 'files' ? (
              <div className="space-y-3">
                {buildPlaybookFiles(playbook.payload, t).map((file) => (
                  <div
                    key={file.filename}
                    className="overflow-hidden rounded-xl border border-[#2d2a26] bg-[#181715] text-[#faf9f5] shadow-sm"
                  >
                    <div className="flex items-center justify-between gap-2 border-b border-[#2d2a26] bg-[#21201d] px-3 py-2">
                      <span className="truncate font-mono text-[11px] font-medium text-[#f0b49e]">
                        {file.filename}
                      </span>
                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleDownloadFile(file.filename, file.content)}
                          className="inline-flex items-center gap-1 rounded border border-[#3d3a35] bg-[#2a2824] px-2 py-0.5 text-[10px] font-medium text-[#e8e4dc] hover:bg-[#36332e]"
                          title={t('output.downloadFileTitle')}
                        >
                          <Download className="h-3 w-3" /> {t('output.download')}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCopyMarkdown(`file-${file.filename}`, file.content)}
                          className="inline-flex items-center gap-1 rounded border border-[#3d3a35] bg-[#2a2824] px-2 py-0.5 text-[10px] font-medium text-[#faf9f5] hover:bg-[#36332e]"
                        >
                          {copiedKind === `file-${file.filename}` ? (
                            <>
                              <Check className="h-3 w-3 text-[#5db872]" /> {t('output.copied')}
                            </>
                          ) : (
                            <>
                              <Copy className="h-3 w-3" /> {t('output.copy')}
                            </>
                          )}
                        </button>
                      </div>
                    </div>
                    <pre className="dark-scroll max-h-60 overflow-auto p-3 font-mono text-[10px] leading-relaxed text-[#e8e4dc]">
                      <code>{file.content}</code>
                    </pre>
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded-xl border border-[#e6dfd8] bg-[#faf9f5] p-4 text-xs shadow-sm">
                <MarkdownView content={playbook.markdown} />
              </div>
            )}
          </div>
        ) : (
          <p className="rounded-xl border border-dashed border-[#d9cfc2] bg-[#faf9f5]/70 p-6 text-center leading-relaxed text-[#6c6a64]">
            {t('output.playbookEmpty')}
          </p>
        )}

        {(comparison?.git_diff.is_git_repo || comparison?.comparison) && (
          <div className="mt-4 rounded-xl border border-[#e6dfd8] bg-[#faf9f5] p-3 text-[11px]">
            <button
              type="button"
              onClick={() => setCompareOpen((o) => !o)}
              className="flex w-full items-center justify-between gap-2 text-left"
            >
              <span className="inline-flex items-center gap-1.5 font-medium text-[#252523]">
                <GitBranch className="h-3.5 w-3.5 text-[#2d7a6c]" />
                {t('output.gitCompare')}
              </span>
              <span className="inline-flex items-center gap-1.5 font-mono text-[10px] text-[#6c6a64]">
                {comparison.git_diff.is_git_repo && (
                  <span>
                    {comparison.git_diff.branch} · {t('output.changedShort', { count: comparison.git_diff.total_changed })}
                  </span>
                )}
                {compareOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
              </span>
            </button>

            {comparison.comparison && (
              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]">
                <span className="rounded-full bg-[#e6f3e9] px-2 py-0.5 font-medium text-[#286336]">
                  {t('output.resolvedCount', { count: comparison.comparison.counts.resolved })}
                </span>
                <span className="rounded-full bg-[#f6ead9] px-2 py-0.5 font-medium text-[#7c4d14]">
                  {t('output.persistingCount', { count: comparison.comparison.counts.persisting })}
                </span>
                <span className="rounded-full bg-[#fae8e8] px-2 py-0.5 font-medium text-[#9c2f2f]">
                  {t('output.newCount', { count: comparison.comparison.counts.new })}
                </span>
              </div>
            )}

            {compareOpen && (
              <div className="mt-2.5 space-y-2 border-t border-[#e6dfd8] pt-2 text-[10px]">
                {comparison.git_diff.changed_files.length > 0 && (
                  <div>
                    <div className="mb-1 font-medium text-[#6c6a64]">{t('output.changedCodeFiles')}</div>
                    <div className="max-h-24 space-y-0.5 overflow-y-auto font-mono">
                      {comparison.git_diff.changed_files.map((f, i) => (
                        <div key={i} className="truncate text-[#3d3d3a]">
                          <span className="mr-1.5 text-[#8c432b]">{f.status}</span>
                          {f.path}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                {comparison.comparison && comparison.previous_session && (
                  <div className="space-y-1">
                    <div className="font-medium text-[#6c6a64]">
                      {t('output.compareWith', { title: comparison.previous_session.title })}
                    </div>
                    {comparison.comparison.resolved.map((f) => (
                      <div key={`res-${f.id}`} className="text-[#286336]">
                        ✓ {f.title}
                      </div>
                    ))}
                    {comparison.comparison.new.map((f) => (
                      <div key={`new-${f.id}`} className="text-[#9c2f2f]">
                        + {f.title}
                      </div>
                    ))}
                    {comparison.comparison.persisting.map((f) => (
                      <div key={`per-${f.id}`} className="text-[#7c4d14]">
                        • {f.title}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {(hasAnalysisEntries || hasPlanningEntries || hasPlaybookEntries || detail.user_notes.length > 0) && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e6dfd8] bg-[#faf9f5] px-3 py-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#3d3d3a]">
                <Archive className="h-3.5 w-3.5 text-[#cc785c]" />
                {t('output.fullArchive')}
              </span>
              {detail.telemetry && (detail.telemetry.total_duration_seconds > 0 || detail.telemetry.total_tokens > 0) && (
                <span className="rounded-full border border-[#e6dfd8] bg-[#f5f0e8] px-2 py-0.5 font-mono text-[10px] text-[#6c6a64]">
                  {formatDurationShort(detail.telemetry.total_duration_seconds, t('feed.unitS'), t('feed.unitM'), t('feed.unitH'))} · {formatTokensShort(detail.telemetry.total_tokens)} tok
                </span>
              )}
            </div>
            <div className="flex gap-1.5">
              <a
                href={api.exportBundleUrl(detail.session.id, 'md')}
                className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#f5f0e8] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
              >
                <Download className="h-3 w-3" /> MD
              </a>
              <a
                href={api.exportBundleUrl(detail.session.id, 'json')}
                className="inline-flex items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#f5f0e8] px-2 py-0.5 text-[10px] font-medium text-[#141413]"
              >
                <Download className="h-3 w-3" /> JSON
              </a>
            </div>
          </div>
        )}

        {detail.user_notes.length > 0 && (
          <div className="mt-4 space-y-1.5 border-t border-[#e6dfd8] pt-3.5">
            <h3 className="text-[10px] font-medium uppercase tracking-[0.12em] text-[#6c6a64]">
              {t('output.steeringNotes')}
            </h3>
            {detail.user_notes.map((n) => (
              <div
                key={n.id}
                className="rounded-lg border border-[#e6dfd8] border-l-2 border-l-[#cc785c] bg-[#faf9f5] p-2.5 text-[11px] text-[#3d3d3a]"
              >
                <span className="mr-1.5 font-mono text-[10px] font-medium text-[#9e4c32]">
                  [{n.phase} · T{n.round_number}]
                </span>
                {n.content}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Controls & Human-in-the-loop steering */}
      <div className="space-y-2 border-t border-[#e6dfd8] bg-[#faf9f5] p-3.5">
        {onToggleSessionMember && detail.session.team.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pb-1">
            <span className="text-[10px] font-medium text-[#6c6a64]">{t('output.sessionTeam')}</span>
            {detail.session.team.map((m) => {
              const enabled = m.enabled !== false
              return (
                <button
                  key={m.codename}
                  type="button"
                  disabled={running}
                  onClick={() => onToggleSessionMember(m.codename)}
                  title={
                    running
                      ? t('output.stopFirstToChangeTeam')
                      : enabled
                      ? t('output.memberActiveTip', { name: m.codename })
                      : t('output.memberPassiveTip', { name: m.codename })
                  }
                  className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium transition disabled:opacity-50 ${
                    enabled
                      ? 'border-[#5db872]/40 bg-[#e6f3e9] text-[#286336] hover:bg-[#d8ebdd]'
                      : 'border-dashed border-[#d9cfc2] bg-[#f5f0e8] text-[#8e8b82] hover:text-[#141413]'
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      enabled ? 'bg-[#3d8b4f]' : 'bg-[#b7afa4]'
                    }`}
                  />
                  {m.codename}
                  {!enabled && <span className="text-[9px]">{t('output.passiveTag')}</span>}
                </button>
              )
            })}
          </div>
        )}

        {detail.is_running && (
          <div className="grid grid-cols-2 gap-1.5">
            <button
              disabled={busy}
              onClick={() => onAction(paused ? 'resume' : 'pause')}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-lg border border-[#d4a017]/50 bg-[#f6ead9] px-2.5 text-[11px] font-medium text-[#7c4d14] disabled:opacity-50"
            >
              {paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
              {paused ? t('output.resume') : t('output.pause')}
            </button>
            <button
              disabled={busy}
              onClick={() => onAction('stop')}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-lg border border-[#c64545]/40 bg-[#fae8e8] px-2.5 text-[11px] font-medium text-[#9c2f2f] disabled:opacity-50"
            >
              <Square className="h-3.5 w-3.5" />
              {t('output.stop')}
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 gap-1.5">
          {!hasAnalysisEntries && !detail.is_running && (
            <button
              disabled={running}
              onClick={() => onAction('start-analysis')}
              className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg bg-[#cc785c] px-4 text-xs font-medium text-white active:bg-[#a9583e] disabled:bg-[#e6dfd8] disabled:text-[#6c6a64]"
            >
              <Play className="h-3.5 w-3.5" />
              {t('output.startAnalysis')}
            </button>
          )}

          {activePhaseEntries.length > 0 && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-1.5">
                <label className="text-[10px] font-medium text-[#6c6a64]">{t('output.scribe')}</label>
                <select
                  value={selectedScribe}
                  onChange={(e) => setSelectedScribe(e.target.value)}
                  className="h-7 flex-1 rounded-md border border-[#e6dfd8] bg-[#fcfbf8] px-2 text-[10px] text-[#141413] outline-none focus:border-[#2d7a6c]"
                >
                  <option value="">{t('output.defaultScribe')}</option>
                  {detail.session.team
                    .filter((m) => m.enabled !== false)
                    .map((m) => (
                      <option key={m.codename} value={m.codename}>
                        {m.codename}
                      </option>
                    ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  disabled={running}
                  onClick={() => onAction('next-round')}
                  className="inline-flex h-9 items-center justify-center gap-1 rounded-lg border border-[#e6dfd8] bg-[#f5f0e8] px-2.5 text-[11px] font-medium text-[#141413] active:bg-[#e8e0d2] disabled:opacity-50"
                >
                  <StepForward className="h-3.5 w-3.5 text-[#6c6a64]" />
                  {needsRound2 ? t('output.continueRound2') : t('output.extraRound')}
                </button>
                <button
                  disabled={running}
                  onClick={() =>
                    onAction(
                      detail.session.phase === 'analysis'
                        ? 'synthesize-report'
                        : detail.session.phase === 'planning'
                        ? 'synthesize-plan'
                        : 'synthesize-playbook',
                      selectedScribe || null
                    )
                  }
                  className="inline-flex h-9 items-center justify-center gap-1 rounded-lg border border-[#2d7a6c]/35 bg-[#e5f1ee] px-2.5 text-[11px] font-medium text-[#1f5c51] disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {detail.session.phase === 'analysis'
                    ? t('output.synthReport')
                    : detail.session.phase === 'planning'
                    ? t('output.synthPlan')
                    : t('output.synthKit')}
                </button>
              </div>
            </div>
          )}

          {activePhaseEntries.length > 0 && hasDisagreements && (
            <button
              disabled={running}
              onClick={() => onAction('resolve-disagreements')}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-lg border border-[#b87324]/40 bg-[#f6ead9] px-3 text-[11px] font-medium text-[#7c4d14] disabled:opacity-50"
            >
              <GitMerge className="h-3.5 w-3.5" />
              {t('output.resolveDisagreements')}
            </button>
          )}

          {report && !hasPlanningEntries && (
            <button
              disabled={running}
              onClick={handleApproveAndPlan}
              className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg bg-[#cc785c] px-4 text-xs font-medium text-white active:bg-[#a9583e] disabled:bg-[#e6dfd8] disabled:text-[#6c6a64]"
            >
              <Play className="h-3.5 w-3.5" />
              {t('output.approveAndPlan')}
            </button>
          )}

          {plan && !hasPlaybookEntries && (
            <button
              disabled={running}
              onClick={() => onAction('start-playbook')}
              className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg bg-[#b87324] px-4 text-xs font-medium text-white active:bg-[#965b19] disabled:bg-[#e6dfd8] disabled:text-[#6c6a64]"
            >
              <BookOpen className="h-3.5 w-3.5" />
              {t('output.startPlaybook')}
            </button>
          )}
        </div>

        {activePhase !== 'analysis' && activePhaseEntries.length > 0 && (
          <button
            disabled={running}
            onClick={() => onAction('restart-phase')}
            className="inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-lg border border-[#b87324]/40 bg-[#faf9f5] px-2.5 text-[11px] font-medium text-[#7c4d14] hover:bg-[#f6ead9] disabled:opacity-50"
            title={t('output.restartPhaseTitle')}
          >
            <RotateCcw className="h-3.5 w-3.5" />
            {t('output.restartPhase', {
              phase: activePhase === 'planning' ? t('sidebar.phase2') : t('sidebar.phase3'),
            })}
          </button>
        )}

        {(hasAnalysisEntries || hasPlanningEntries || hasPlaybookEntries || detail.user_notes.length > 0 || detail.session.status === 'stopped' || detail.session.status === 'failed') && (
          <div className="grid grid-cols-2 gap-1.5">
            <button
              disabled={busy}
              onClick={() => onAction('restart')}
              className="inline-flex h-9 items-center justify-center gap-1 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 text-[11px] font-medium text-[#252523] active:bg-[#efe9de] disabled:opacity-50"
              title={t('output.restartTitle')}
            >
              <RotateCcw className="h-3.5 w-3.5 text-[#6c6a64]" />
              {t('output.restart')}
            </button>
            <button
              disabled={busy}
              onClick={() => onAction('clear')}
              className="inline-flex h-9 items-center justify-center gap-1 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 text-[11px] font-medium text-[#6c6a64] active:bg-[#efe9de] disabled:opacity-50"
              title={t('output.clearTitle')}
            >
              <Eraser className="h-3.5 w-3.5" />
              {t('output.clear')}
            </button>
          </div>
        )}

        <form onSubmit={handleNote} className="flex gap-1.5 pt-0.5">
          <input
            value={noteText}
            onChange={(e) => setNoteText(e.target.value)}
            placeholder={t('output.notePlaceholder')}
            className="h-10 flex-1 rounded-lg border border-[#e6dfd8] bg-[#fcfbf8] px-3 text-xs text-[#141413] outline-none placeholder:text-[#8e8b82] focus:border-[#cc785c] focus:ring-2 focus:ring-[#cc785c]/20"
          />
          <button
            type="submit"
            disabled={sendingNote || !noteText.trim()}
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-[#e6dfd8] bg-[#efe9de] text-[#141413] active:bg-[#e8e0d2] disabled:opacity-50"
            title={t('output.addNoteTitle')}
          >
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </aside>
  )
}
