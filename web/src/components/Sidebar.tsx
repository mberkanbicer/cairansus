import { useState } from 'react'
import { Check, FolderGit2, HelpCircle, Minus, Search, Trash2, X } from 'lucide-react'
import type { ConsensusMatrix, SessionDetail, SessionSummary } from '../types'
import { statusColor } from '../api'
import { useI18n } from '../i18n'

interface SidebarProps {
  sessions: SessionSummary[]
  selectedId: string | null
  detail: SessionDetail | null
  selectedItemId?: string | null
  onSelectItem?: (id: string) => void
  onSelect: (id: string) => void
  onDelete: (id: string) => void
}

function StanceIcon({
  stance,
  ownerTitle,
  pendingTitle,
}: {
  stance: string
  ownerTitle: string
  pendingTitle: string
}) {
  switch (stance) {
    case 'OWNER':
      return (
        <span
          title={ownerTitle}
          className="inline-flex h-5 w-5 items-center justify-center rounded bg-[#e8e0d2] text-[10px] font-bold text-[#252523]"
        >
          ●
        </span>
      )
    case 'AGREE':
    case 'ACCEPTED':
    case 'REVISED':
    case 'DEFENDED_WITH_EVIDENCE':
      return (
        <span
          title={stance}
          className="inline-flex h-5 w-5 items-center justify-center rounded bg-[#e6f3e9] text-[#286336]"
        >
          <Check className="h-3 w-3" />
        </span>
      )
    case 'PARTIALLY_AGREE':
    case 'SUGGEST_REVISION':
      return (
        <span
          title={stance}
          className="inline-flex h-5 w-5 items-center justify-center rounded bg-[#f6ead9] text-[#8c5718]"
        >
          <Minus className="h-3 w-3" />
        </span>
      )
    case 'DISAGREE':
      return (
        <span
          title={stance}
          className="inline-flex h-5 w-5 items-center justify-center rounded bg-[#fae8e8] text-[#9c2f2f]"
        >
          <X className="h-3 w-3" />
        </span>
      )
    default:
      return (
        <span
          title={pendingTitle}
          className="inline-flex h-5 w-5 items-center justify-center rounded bg-[#efe9de] text-[#8e8b82]"
        >
          <HelpCircle className="h-3 w-3" />
        </span>
      )
  }
}

function MatrixSection({
  matrix,
  title,
  selectedItemId,
  onSelectItem,
  emptyText,
  consensusText,
}: {
  matrix: ConsensusMatrix
  title: string
  selectedItemId?: string | null
  onSelectItem?: (id: string) => void
  emptyText: string
  consensusText: string
}) {
  const { t } = useI18n()
  if (!matrix.rows.length) {
    return (
      <div className="rounded-xl border border-dashed border-[#d9cfc2] bg-[#faf9f5]/60 p-3 text-center text-[11px] text-[#8e8b82]">
        {emptyText}
      </div>
    )
  }

  const activeSet =
    matrix.active_codenames && matrix.active_codenames.length > 0
      ? new Set(matrix.active_codenames)
      : null

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-[11px]">
        <span className="font-medium uppercase tracking-[0.12em] text-[#6c6a64]">{title}</span>
        <span className="rounded-full bg-[#efe9de] px-2 py-0.5 font-mono text-[10px] text-[#252523]">
          {consensusText}
        </span>
      </div>
      <div className="overflow-x-auto rounded-xl border border-[#e6dfd8] bg-[#faf9f5]">
        <table className="w-full text-left text-[11px]">
          <thead className="border-b border-[#e6dfd8] bg-[#efe9de]/70 text-[#3d3d3a]">
            <tr>
              <th className="px-2.5 py-1.5 font-medium">ID</th>
              {matrix.codenames.map((cn) => {
                const isPassive = activeSet !== null && !activeSet.has(cn)
                return (
                  <th
                    key={cn}
                    className={`px-1.5 py-1.5 text-center font-medium ${isPassive ? 'opacity-45 line-through' : ''}`}
                    title={isPassive ? t('topbar.passiveTooltip', { name: cn }) : cn}
                  >
                    {cn.slice(0, 5)}
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#ebe6df]">
            {matrix.rows.map((row) => {
              const isSelected = selectedItemId === row.id
              return (
                <tr
                  key={row.id}
                  title={t('sidebar.clickToFilter', { title: row.title })}
                  onClick={() => onSelectItem?.(row.id)}
                  className={`transition ${onSelectItem ? 'cursor-pointer' : ''} ${
                    isSelected ? 'bg-[#f7e9e3]' : 'hover:bg-[#f5f0e8]'
                  }`}
                >
                  <td className="px-2.5 py-1.5 font-mono text-[10px] text-[#252523]">{row.id}</td>
                  {matrix.codenames.map((cn) => {
                    const isPassive = activeSet !== null && !activeSet.has(cn)
                    return (
                      <td
                        key={cn}
                        className={`px-1.5 py-1.5 text-center ${isPassive ? 'opacity-40' : ''}`}
                      >
                        <StanceIcon
                          stance={row.stances[cn] ?? 'PENDING'}
                          ownerTitle={t('sidebar.ownerTitle')}
                          pendingTitle={t('sidebar.pendingTitle')}
                        />
                      </td>
                    )
                  })}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function Sidebar({
  sessions,
  selectedId,
  detail,
  selectedItemId = null,
  onSelectItem,
  onSelect,
  onDelete,
}: SidebarProps) {
  const { t } = useI18n()
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null)
  const [sessionSearch, setSessionSearch] = useState('')
  const needle = sessionSearch.trim().toLowerCase()
  const filteredSessions = needle
    ? sessions.filter(
        (s) =>
          s.title.toLowerCase().includes(needle) ||
          s.target_dir.toLowerCase().includes(needle)
      )
    : sessions

  return (
    <aside className="flex h-full w-full flex-col gap-4 overflow-y-auto border-r border-[#e6dfd8] bg-[#f5f0e8] p-3.5 lg:w-72 xl:w-80">
      <div className="space-y-2.5">
        <div className="flex items-center justify-between">
          <h2 className="text-[11px] font-medium uppercase tracking-[0.12em] text-[#6c6a64]">
            {t('sidebar.sessions', { count: sessions.length })}
          </h2>
        </div>
        {sessions.length > 3 && (
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-[#8e8b82]" />
            <input
              value={sessionSearch}
              onChange={(e) => setSessionSearch(e.target.value)}
              placeholder={t('sidebar.searchPlaceholder')}
              className="h-8 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] pl-7 pr-6 text-[11px] text-[#141413] outline-none placeholder:text-[#8e8b82] focus:border-[#cc785c]"
            />
            {sessionSearch && (
              <button
                type="button"
                onClick={() => setSessionSearch('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-[#8e8b82] hover:text-[#141413]"
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </div>
        )}
        {sessions.length === 0 ? (
          <p className="rounded-xl border border-dashed border-[#d9cfc2] bg-[#faf9f5]/70 p-3.5 text-center text-xs leading-relaxed text-[#6c6a64]">
            {t('sidebar.noSessions')}
          </p>
        ) : (
          <div className="space-y-2">
            {filteredSessions.map((s) => {
              const active = s.id === selectedId
              const badgeColor = statusColor(s.status)
              const statusKey = `status.${s.status}`
              const statusText = t(statusKey) !== statusKey ? t(statusKey) : s.status
              const confirming = confirmDeleteId === s.id
              return (
                <div
                  key={s.id}
                  onClick={() => onSelect(s.id)}
                  className={`group cursor-pointer rounded-xl border p-3 transition ${
                    active
                      ? 'border-[#cc785c] bg-[#faf9f5] shadow-sm'
                      : 'border-[#e6dfd8] bg-[#fcfbf8]/80'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="line-clamp-1 font-serif text-[15px] font-normal leading-snug text-[#141413]">
                      {s.title}
                    </span>
                    {confirming ? (
                      <div
                        className="flex shrink-0 items-center gap-1"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          onClick={() => {
                            setConfirmDeleteId(null)
                            onDelete(s.id)
                          }}
                          className="rounded bg-[#c64545] px-1.5 py-0.5 text-[10px] font-medium text-white hover:bg-[#a63434]"
                        >
                          {t('sidebar.deleteConfirm')}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          className="rounded border border-[#e6dfd8] bg-[#faf9f5] px-1.5 py-0.5 text-[10px] text-[#6c6a64] hover:text-[#141413]"
                        >
                          {t('sidebar.cancel')}
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          setConfirmDeleteId(s.id)
                        }}
                        className="text-[#8e8b82] opacity-0 transition hover:text-[#9c2f2f] group-hover:opacity-100"
                        title={t('sidebar.deleteTitle')}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                  <div className="mt-1 flex items-center gap-1.5 text-[10px] text-[#6c6a64]">
                    <FolderGit2 className="h-3 w-3 shrink-0" />
                    <span className="truncate font-mono">{s.target_dir.split(/[\\/]/).pop()}</span>
                  </div>
                  <div className="mt-2.5 flex items-center justify-between text-[10px]">
                    <span className="text-[#6c6a64]">
                      {s.phase === 'analysis'
                        ? t('sidebar.phase1')
                        : s.phase === 'planning'
                        ? t('sidebar.phase2')
                        : t('sidebar.phase3')}{' '}
                      · {t('sidebar.roundShort', { round: s.current_round })}
                    </span>
                    <span className={`rounded-full px-2 py-0.5 font-medium ${badgeColor}`}>
                      {statusText}
                    </span>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {detail && (
        <div className="space-y-4 border-t border-[#e6dfd8] pt-3.5">
          <div className="rounded-xl border border-[#e6dfd8] bg-[#faf9f5] p-3 text-xs">
            <div className="flex items-center justify-between text-[11px] text-[#6c6a64]">
              <span>{t('sidebar.activePhase')}</span>
              <span className="font-medium text-[#141413]">
                {detail.session.phase === 'analysis'
                  ? t('sidebar.phase1Name')
                  : detail.session.phase === 'planning'
                  ? t('sidebar.phase2Name')
                  : t('sidebar.phase3Name')}
              </span>
            </div>
            <div className="mt-1.5 flex items-center justify-between text-[11px] text-[#6c6a64]">
              <span>{t('sidebar.activeRound')}</span>
              <span className="font-mono text-[#141413]">
                {detail.session.current_round > detail.session.max_rounds
                  ? t('sidebar.extraRound', { round: detail.session.current_round })
                  : `${detail.session.current_round} / ${detail.session.max_rounds}`}
              </span>
            </div>
          </div>

          <MatrixSection
            matrix={detail.consensus_matrix.analysis}
            title={t('sidebar.matrixAnalysis')}
            emptyText={t('sidebar.matrixEmpty', { title: t('sidebar.matrixAnalysis') })}
            consensusText={t('sidebar.consensusCount', {
              agreed: detail.consensus_matrix.analysis.agreed_items,
              total: detail.consensus_matrix.analysis.total_items,
            })}
            selectedItemId={selectedItemId}
            onSelectItem={onSelectItem}
          />
          {(detail.session.phase === 'planning' ||
            detail.session.phase === 'playbook' ||
            detail.consensus_matrix.planning.rows.length > 0) && (
            <MatrixSection
              matrix={detail.consensus_matrix.planning}
              title={t('sidebar.matrixPlan')}
              emptyText={t('sidebar.matrixEmpty', { title: t('sidebar.matrixPlan') })}
              consensusText={t('sidebar.consensusCount', {
                agreed: detail.consensus_matrix.planning.agreed_items,
                total: detail.consensus_matrix.planning.total_items,
              })}
              selectedItemId={selectedItemId}
              onSelectItem={onSelectItem}
            />
          )}
          {(detail.session.phase === 'playbook' ||
            detail.consensus_matrix.playbook?.rows?.length > 0) && (
            <MatrixSection
              matrix={detail.consensus_matrix.playbook}
              title={t('sidebar.matrixKit')}
              emptyText={t('sidebar.matrixEmpty', { title: t('sidebar.matrixKit') })}
              consensusText={t('sidebar.consensusCount', {
                agreed: detail.consensus_matrix.playbook.agreed_items,
                total: detail.consensus_matrix.playbook.total_items,
              })}
              selectedItemId={selectedItemId}
              onSelectItem={onSelectItem}
            />
          )}
        </div>
      )}
    </aside>
  )
}
