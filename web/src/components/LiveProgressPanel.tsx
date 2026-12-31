import { useEffect, useState } from 'react'
import {
  Activity,
  AlertCircle,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  FileSearch,
  Loader2,
  Minimize2,
  Sparkles,
} from 'lucide-react'
import type { LiveAgentState } from '../types'
import { useI18n } from '../i18n'

interface LiveProgressPanelProps {
  agents: LiveAgentState[]
  teamCodenames: string[]
  isRunning: boolean
}

const ROUND_LABELS: Record<string, string> = {
  blind_review: 'Tur 1 · Kör İnceleme',
  cross_critique: 'Tur 2 · Çapraz Eleştiri',
  revision: 'Savunma & Revizyon',
  plan_blind: 'Plan Tur 1 · Bağımsız Öneri',
  plan_critique: 'Plan Tur 2 · Çapraz Değerlendirme',
  plan_revision: 'Plan Savunma & Revizyon',
  disagreement_resolution: 'Alternatif Sentez Turu',
  synthesis: 'Sentez',
  report_signoff: 'Rapor Onay Turu',
  plan_signoff: 'Plan Onay Turu',
  playbook_blind: 'Kit Tur 1 · Bağımsız Öneri',
  playbook_critique: 'Kit Tur 2 · Çapraz Değerlendirme',
  playbook_revision: 'Kit Savunma & Revizyon',
  playbook_signoff: 'Kit Onay Turu',
}

// Warm dark-surface accents per DESIGN.md dark product cards (6 tones for expanded rosters)
const DARK_DOTS = ['#cc785c', '#5db8a6', '#e8a55a', '#d17a83', '#89a870', '#a8a299']

function EventIcon({ kind }: { kind: string }) {
  switch (kind) {
    case 'tool_call':
      return <FileSearch className="h-3 w-3 shrink-0 text-[#5db8a6]" />
    case 'thinking':
      return <Brain className="h-3 w-3 shrink-0 text-[#e8a55a]" />
    case 'compaction':
      return <Minimize2 className="h-3 w-3 shrink-0 text-[#d4a017]" />
    case 'usage':
      return <Sparkles className="h-3 w-3 shrink-0 text-[#5db872]" />
    default:
      return <Activity className="h-3 w-3 shrink-0 text-[#a09d96]" />
  }
}

function formatElapsed(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '0s'
  const s = Math.floor(seconds)
  if (s < 60) return `${s}s`
  return `${Math.floor(s / 60)}dk ${s % 60}s`
}

function formatEventTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString('tr-TR', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    })
  } catch {
    return ''
  }
}

export function LiveProgressPanel({
  agents,
  teamCodenames,
  isRunning,
}: LiveProgressPanelProps) {
  const { t } = useI18n()
  const [collapsed, setCollapsed] = useState(false)
  const [nowMs, setNowMs] = useState(() => Date.now())

  const hasRunning = isRunning || agents.some((a) => a.status === 'running')

  useEffect(() => {
    if (!hasRunning) return
    setCollapsed(false)
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [hasRunning])

  if (!agents.length && !isRunning) return null

  const doneCount = agents.filter((a) => a.status !== 'running').length
  const totalCount = Math.max(agents.length, teamCodenames.length)
  const refAgent = agents[0]
  const roundLabel = refAgent
    ? `${
        refAgent.phase === 'analysis'
          ? t('sidebar.phase1')
          : refAgent.phase === 'planning'
          ? t('sidebar.phase2')
          : t('sidebar.phase3')
      } · ${
        refAgent.round_type === 'synthesis' && refAgent.attempt && refAgent.max_attempts
          ? t('live.synthesisAttempt', { attempt: refAgent.attempt, max: refAgent.max_attempts })
          : ROUND_LABELS[refAgent.round_type] ?? refAgent.round_type
      } (${t('sidebar.roundShort', { round: refAgent.round_number })})`
    : t('live.runningFallback')

  return (
    <div className="mx-4 mt-3 overflow-hidden rounded-xl border border-[#2d2a26] bg-[#181715] text-[#faf9f5] shadow-md">
      <button
        type="button"
        onClick={() => setCollapsed((c) => !c)}
        className="flex w-full items-center justify-between gap-3 border-b border-[#252320] bg-[#1f1e1b] px-3.5 py-2.5 text-left text-xs"
      >
        <div className="flex items-center gap-2">
          <div className="mr-1 flex items-center gap-1" aria-hidden="true">
            <span className="h-2 w-2 rounded-full bg-[#cc785c]" />
            <span className="h-2 w-2 rounded-full bg-[#e8a55a]" />
            <span className="h-2 w-2 rounded-full bg-[#5db872]" />
          </div>
          {hasRunning ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-[#cc785c]" />
          ) : (
            <CheckCircle2 className="h-3.5 w-3.5 text-[#5db872]" />
          )}
          <span className="font-medium text-[#faf9f5]">{t('live.title')}</span>
          <span className="rounded bg-[#252320] px-2 py-0.5 font-mono text-[10px] text-[#a09d96]">
            {roundLabel}
          </span>
        </div>

        <div className="flex items-center gap-2 text-[11px]">
          <span
            className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
              hasRunning
                ? 'bg-[#cc785c]/20 text-[#f0b49e]'
                : 'bg-[#5db872]/20 text-[#9ad9a8]'
            }`}
          >
            {t('live.completedCount', { done: doneCount, total: totalCount })}
          </span>
          {collapsed ? (
            <ChevronDown className="h-4 w-4 text-[#a09d96]" />
          ) : (
            <ChevronUp className="h-4 w-4 text-[#a09d96]" />
          )}
        </div>
      </button>

      {!collapsed && (
        <div
          className={`grid grid-cols-1 gap-2 p-3 ${
            teamCodenames.length <= 1
              ? ''
              : teamCodenames.length === 2
              ? '2xl:grid-cols-2'
              : '2xl:grid-cols-3'
          }`}
        >
          {teamCodenames.map((cn, idx) => {
            const ag = agents.find((a) => a.codename === cn)
            const dotColor = DARK_DOTS[idx % DARK_DOTS.length]
            const startedMs = ag?.started_at ? Date.parse(ag.started_at) : nowMs
            const elapsedSec =
              ag?.status === 'running'
                ? (nowMs - startedMs) / 1000
                : (ag?.duration_seconds ?? 0)

            return (
              <div
                key={cn}
                className="flex min-w-0 flex-col rounded-lg border border-[#2d2a26] bg-[#1f1e1b] p-2.5 text-[11px]"
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <div className="flex min-w-0 items-center gap-1.5">
                    <span
                      className={`h-2 w-2 shrink-0 rounded-full ${ag?.status === 'running' ? 'animate-pulse' : ''}`}
                      style={{ backgroundColor: dotColor }}
                    />
                    <span className="truncate font-medium text-[#faf9f5]">{cn}</span>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5 whitespace-nowrap font-mono text-[10px] text-[#a09d96]">
                    {ag && (
                      <>
                        <span className="inline-flex items-center gap-0.5">
                          <Clock className="h-2.5 w-2.5" />
                          {formatElapsed(elapsedSec)}
                        </span>
                        <span className="rounded bg-[#252320] px-1.5 py-0.5 text-[#faf9f5]">
                          {t('live.steps', { count: ag.step_count })}
                        </span>
                      </>
                    )}
                    {ag?.status === 'running' && (
                      <Loader2 className="h-3 w-3 animate-spin text-[#cc785c]" />
                    )}
                    {ag?.status === 'completed' && (
                      <CheckCircle2 className="h-3 w-3 text-[#5db872]" />
                    )}
                    {ag?.status === 'failed' && (
                      <AlertCircle className="h-3 w-3 text-[#e07070]" />
                    )}
                  </div>
                </div>

                {!ag ? (
                  <p className="mt-1.5 text-[10px] text-[#a09d96]">
                    {refAgent?.round_type === 'synthesis'
                      ? t('live.scribeSynthesizing')
                      : refAgent?.round_type?.endsWith('_signoff')
                      ? t('live.scribeWaitingPeers')
                      : isRunning
                      ? t('live.starting')
                      : t('live.queued')}
                  </p>
                ) : (
                  <>
                    <div
                      className={`mt-1.5 truncate rounded border px-2 py-1 font-mono text-[10px] ${
                        ag.status === 'failed'
                          ? 'border-[#c64545]/40 bg-[#c64545]/15 text-[#f0a5a5]'
                          : ag.status === 'completed'
                          ? 'border-[#5db872]/35 bg-[#5db872]/10 text-[#9ad9a8]'
                          : 'border-[#2d2a26] bg-[#181715] text-[#faf9f5]'
                      }`}
                      title={ag.last_summary}
                    >
                      {ag.last_summary}
                    </div>

                    {ag.recent_events.length > 0 && (
                      <div className="dark-scroll mt-1.5 max-h-20 space-y-0.5 overflow-y-auto pr-1">
                        {[...ag.recent_events].reverse().slice(0, 5).map((ev, eIdx) => (
                          <div
                            key={`${ev.timestamp}-${eIdx}`}
                            className="flex min-w-0 items-center gap-1.5 font-mono text-[10px] text-[#a09d96]"
                          >
                            <EventIcon kind={ev.kind} />
                            <span className="shrink-0 text-[9px] text-[#78756e]">
                              {formatEventTime(ev.timestamp)}
                            </span>
                            <span className="min-w-0 flex-1 truncate text-[#d8d4cc]" title={ev.summary}>
                              {ev.summary}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
