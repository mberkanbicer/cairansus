import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  FolderOpen,
  Globe,
  KeyRound,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  Terminal,
  Trash2,
  X,
  XCircle,
} from 'lucide-react'
import { SUPPORTED_LOCALES, useI18n, type LocaleCode } from '../i18n'
import type {
  AgentPersona,
  AuditProfile,
  DiscoveredCli,
  ProviderKind,
  ProviderQuota,
  ProviderStatus,
  SavedApiKey,
} from '../types'
import { api } from '../api'

const PROVIDER_TYPE_OPTIONS: Array<{ value: ProviderKind; key: string; short: string }> = [
  { value: 'claude', key: 'topbar.provider.claude', short: 'claude' },
  { value: 'codex', key: 'topbar.provider.codex', short: 'codex' },
  { value: 'agy', key: 'topbar.provider.agy', short: 'agy' },
  { value: 'custom_cli', key: 'topbar.provider.custom_cli', short: 'CLI' },
  { value: 'openai_api', key: 'topbar.provider.openai_api', short: 'API' },
  { value: 'anthropic_api', key: 'topbar.provider.anthropic_api', short: 'API' },
  { value: 'gemini_api', key: 'topbar.provider.gemini_api', short: 'API' },
]

function isBuiltinCli(kind: ProviderKind): boolean {
  return kind === 'claude' || kind === 'codex' || kind === 'agy'
}

function isApiProvider(kind: ProviderKind): boolean {
  return kind === 'openai_api' || kind === 'anthropic_api' || kind === 'gemini_api'
}

function providerShortLabel(kind: ProviderKind): string {
  return PROVIDER_TYPE_OPTIONS.find((o) => o.value === kind)?.short ?? kind
}

function quotaTone(pct: number | null): string {
  if (pct === null) return 'bg-[#efe9de] text-[#8e8b82] border-[#e6dfd8]'
  if (pct >= 50) return 'bg-[#e6f3e9] text-[#286336] border-[#5db872]/35'
  if (pct >= 20) return 'bg-[#f6ead9] text-[#8c5718] border-[#d4a017]/40'
  return 'bg-[#fae8e8] text-[#9c2f2f] border-[#c64545]/35'
}

function formatReset(iso: string | null, locale: string): string {
  if (!iso) return '-'
  try {
    return new Date(iso).toLocaleString(locale, {
      day: '2-digit',
      month: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return iso
  }
}

function formatDelta(delta: number | null): string {
  if (delta === null || delta === 0) return ''
  return delta > 0 ? ` (+${delta.toFixed(0)})` : ` (${delta.toFixed(0)})`
}

function QuotaBadges({ quota }: { quota: ProviderQuota | null }) {
  const { locale, t } = useI18n()
  if (!quota || (quota.five_hour_remaining_pct === null && quota.weekly_remaining_pct === null)) {
    return (
      <span
        className="rounded border border-[#e6dfd8] bg-[#efe9de] px-1.5 py-0.5 font-mono text-[10px] text-[#8e8b82]"
        title={t('topbar.quotaEmptyTip')}
      >
        {t('topbar.quota5hShort')} — · {t('topbar.quota7dShort')} —
      </span>
    )
  }

  return (
    <div className="flex items-center gap-1 font-mono text-[10px]">
      {quota.five_hour_remaining_pct !== null && (
        <span
          className={`rounded border px-1.5 py-0.5 ${quotaTone(quota.five_hour_remaining_pct)}`}
          title={t('topbar.quota5hTip', { reset: formatReset(quota.five_hour_resets_at, locale) })}
        >
          {t('topbar.quota5hShort')} %{quota.five_hour_remaining_pct.toFixed(0)}
          {formatDelta(quota.five_hour_delta)}
        </span>
      )}
      {quota.weekly_remaining_pct !== null && (
        <span
          className={`rounded border px-1.5 py-0.5 ${quotaTone(quota.weekly_remaining_pct)}`}
          title={t('topbar.quota7dTip', { reset: formatReset(quota.weekly_resets_at, locale) })}
        >
          {t('topbar.quota7dShort')} %{quota.weekly_remaining_pct.toFixed(0)}
          {formatDelta(quota.weekly_delta)}
        </span>
      )}
    </div>
  )
}

interface TopBarProps {
  providers: ProviderStatus[]
  loadingProviders: boolean
  team: AgentPersona[]
  apiKeys: SavedApiKey[]
  onRefreshProviders: () => void
  onResetQuotaBaselines: () => void
  onLoginProvider: (provider: ProviderKind) => void
  onTeamChange: (team: AgentPersona[]) => Promise<void>
  onToggleMember: (index: number) => Promise<void>
  onCreateApiKey: (label: string, secret: string) => Promise<SavedApiKey>
  onDeleteApiKey: (id: string) => Promise<void>
  onCreateSession: (data: {
    title: string
    target_dir: string
    task: string
    max_rounds: number
    allowed_extra_dirs?: string[]
    language?: string
  }) => Promise<void>
  openNewSignal?: number
  openTeamSignal?: number
}

function RadialMark() {
  return (
    <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0" fill="none" aria-hidden="true">
      <circle cx="12" cy="12" r="2.2" fill="#cc785c" />
      <path
        d="M12 2.5V6.5M12 17.5V21.5M2.5 12H6.5M17.5 12H21.5M5.3 5.3L8.1 8.1M15.9 15.9L18.7 18.7M18.7 5.3L15.9 8.1M8.1 15.9L5.3 18.7"
        stroke="#141413"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  )
}

function nextCodename(existing: AgentPersona[], base: string): string {
  const taken = new Set(existing.map((e) => e.codename.toLowerCase()))
  let n = 1
  while (taken.has(`${base}-${n}`.toLowerCase())) {
    n += 1
  }
  return `${base}-${n}`
}

export function TopBar({
  providers,
  loadingProviders,
  team,
  apiKeys,
  onRefreshProviders,
  onResetQuotaBaselines,
  onLoginProvider,
  onTeamChange,
  onToggleMember,
  onCreateApiKey,
  onDeleteApiKey,
  onCreateSession,
  openNewSignal = 0,
  openTeamSignal = 0,
}: TopBarProps) {
  const { locale, setLocale, t } = useI18n()
  const [showNewModal, setShowNewModal] = useState(false)
  const [showTeamModal, setShowTeamModal] = useState(false)
  const [title, setTitle] = useState('')
  const [targetDir, setTargetDir] = useState('')
  const [task, setTask] = useState('')
  const [auditProfiles, setAuditProfiles] = useState<AuditProfile[]>([])
  const [selectedProfileId, setSelectedProfileId] = useState<string>('full_deep_audit')
  const [maxRounds, setMaxRounds] = useState(3)
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  const [discoveredClis, setDiscoveredClis] = useState<DiscoveredCli[] | null>(null)
  const [discoveringClis, setDiscoveringClis] = useState(false)
  const [recentFolders, setRecentFolders] = useState<string[]>([])
  const [pickingFolder, setPickingFolder] = useState(false)
  const [extraDirs, setExtraDirs] = useState<string[]>([])
  const [extraDirInput, setExtraDirInput] = useState('')
  const [showExtraDirs, setShowExtraDirs] = useState(false)

  useEffect(() => {
    if (openNewSignal > 0) setShowNewModal(true)
  }, [openNewSignal])

  useEffect(() => {
    if (openTeamSignal > 0) openTeamModal()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openTeamSignal])

  useEffect(() => {
    if (!showNewModal && !showTeamModal) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setShowNewModal(false)
        setShowTeamModal(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [showNewModal, showTeamModal])

  useEffect(() => {
    if (!showNewModal) return
    let cancelled = false
    api
      .getRecentFolders()
      .then((res) => {
        if (!cancelled) setRecentFolders(res.folders)
      })
      .catch(() => {})
    api
      .getAuditProfiles(locale)
      .then((res) => {
        if (cancelled) return
        setAuditProfiles(res.profiles)
        setSelectedProfileId((curId) => {
          if (curId === 'custom') return curId
          const activeProf = res.profiles.find((p) => p.id === curId)
          if (activeProf && activeProf.task) {
            setTask(activeProf.task)
            return curId
          }
          const def = res.profiles.find((p) => p.id === 'full_deep_audit')
          if (def && def.task) {
            setTask(def.task)
            return def.id
          }
          return curId
        })
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [showNewModal, locale])

  const handlePickFolder = async () => {
    setPickingFolder(true)
    try {
      const res = await api.pickFolder()
      if (res.path) setTargetDir(res.path)
    } catch (err) {
      setFormError(err instanceof Error ? err.message : String(err))
    } finally {
      setPickingFolder(false)
    }
  }

  const [draftTeam, setDraftTeam] = useState<AgentPersona[]>(team)
  const [teamError, setTeamError] = useState<string | null>(null)
  const [savingTeam, setSavingTeam] = useState(false)
  const [testResults, setTestResults] = useState<
    Record<number, { ok: boolean; detail: string; loading?: boolean }>
  >({})
  const [keyFormIdx, setKeyFormIdx] = useState<number | null>(null)
  const [newKeyLabel, setNewKeyLabel] = useState('')
  const [newKeySecret, setNewKeySecret] = useState('')
  const [savingKey, setSavingKey] = useState(false)

  const activeTeam = team.filter((m) => m.enabled !== false)

  const openTeamModal = () => {
    setDraftTeam(
      team.map((t) => ({
        ...t,
        enabled: t.enabled !== false,
        cli_args: [...(t.cli_args ?? [])],
      }))
    )
    setTeamError(null)
    setTestResults({})
    setKeyFormIdx(null)
    setDiscoveredClis(null)
    setShowTeamModal(true)
  }

  const handleDiscoverClis = async () => {
    setDiscoveringClis(true)
    setTeamError(null)
    try {
      const res = await api.discoverClis(locale)
      setDiscoveredClis(res.clis)
    } catch (err) {
      setTeamError(err instanceof Error ? err.message : String(err))
    } finally {
      setDiscoveringClis(false)
    }
  }

  const handleAddDiscoveredCli = (cli: DiscoveredCli) => {
    setDraftTeam((prev) => {
      const taken = new Set(prev.map((m) => m.codename.toLowerCase()))
      const codename = taken.has(cli.suggested_codename.toLowerCase())
        ? nextCodename(prev, cli.suggested_codename)
        : cli.suggested_codename
      return [
        ...prev,
        {
          codename,
          provider: cli.suggested_provider,
          model: cli.suggested_model,
          effort: isBuiltinCli(cli.suggested_provider) ? 'medium' : null,
          enabled: true,
          cli_command:
            cli.suggested_provider === 'custom_cli' ? cli.binary_path : null,
          cli_args:
            cli.suggested_provider === 'custom_cli' ? [...cli.suggested_args] : [],
        },
      ]
    })
  }

  const updateMember = (idx: number, patch: Partial<AgentPersona>) => {
    setDraftTeam((prev) => prev.map((m, i) => (i === idx ? { ...m, ...patch } : m)))
  }

  const handleAddCliMember = () => {
    setDraftTeam((prev) => [
      ...prev,
      {
        codename: nextCodename(prev, 'CLI'),
        provider: 'custom_cli',
        model: null,
        effort: null,
        enabled: true,
        cli_command: '',
        cli_args: ['-p', '{prompt}'],
      },
    ])
  }

  const handleAddApiMember = () => {
    setDraftTeam((prev) => [
      ...prev,
      {
        codename: nextCodename(prev, 'API'),
        provider: 'openai_api',
        model: 'gpt-4.1',
        effort: null,
        enabled: true,
        api_base_url: null,
        api_key_env: 'OPENAI_API_KEY',
        api_key_id: apiKeys[0]?.id ?? null,
      },
    ])
  }

  const handleDeleteMember = (idx: number) => {
    if (draftTeam.length <= 1) return
    setDraftTeam((prev) => prev.filter((_, i) => i !== idx))
    setTestResults({})
    setKeyFormIdx(null)
  }

  const handleTestMember = async (idx: number) => {
    const member = draftTeam[idx]
    if (!member) return
    setTestResults((prev) => ({
      ...prev,
      [idx]: { ok: false, detail: t('topbar.testing'), loading: true },
    }))
    try {
      const res = await api.testTeamMember(member)
      setTestResults((prev) => ({
        ...prev,
        [idx]: { ok: res.authenticated, detail: res.detail },
      }))
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [idx]: { ok: false, detail: err instanceof Error ? err.message : String(err) },
      }))
    }
  }

  const handleSaveNewApiKey = async (idx: number) => {
    if (!newKeyLabel.trim() || !newKeySecret.trim()) return
    setSavingKey(true)
    setTeamError(null)
    try {
      const created = await onCreateApiKey(newKeyLabel.trim(), newKeySecret.trim())
      updateMember(idx, { api_key_id: created.id })
      setNewKeyLabel('')
      setNewKeySecret('')
      setKeyFormIdx(null)
    } catch (err) {
      setTeamError(err instanceof Error ? err.message : String(err))
    } finally {
      setSavingKey(false)
    }
  }

  const handleSaveTeam = async () => {
    setTeamError(null)
    const cleaned: AgentPersona[] = draftTeam.map((t) => ({
      ...t,
      codename: t.codename.trim(),
      model: t.model?.trim() ? t.model.trim() : null,
      effort: t.effort?.trim() ? t.effort.trim() : null,
      enabled: t.enabled !== false,
      cli_command: t.cli_command?.trim() ? t.cli_command.trim() : null,
      cli_args: (t.cli_args ?? []).filter((a) => a.length > 0),
      api_base_url: t.api_base_url?.trim() ? t.api_base_url.trim() : null,
      api_key_env: t.api_key_env?.trim() ? t.api_key_env.trim() : null,
      api_key_id: t.api_key_id?.trim() ? t.api_key_id.trim() : null,
    }))
    if (cleaned.some((m) => !m.codename)) {
      setTeamError(t('topbar.errCodenameRequired'))
      return
    }
    const unique = new Set(cleaned.map((m) => m.codename.toLowerCase()))
    if (unique.size !== cleaned.length) {
      setTeamError(t('topbar.errCodenameUnique'))
      return
    }
    if (!cleaned.some((m) => m.enabled !== false)) {
      setTeamError(t('topbar.errMinOneActive'))
      return
    }
    setSavingTeam(true)
    try {
      await onTeamChange(cleaned)
      setShowTeamModal(false)
    } catch (err) {
      setTeamError(err instanceof Error ? err.message : String(err))
    } finally {
      setSavingTeam(false)
    }
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setFormError(null)
    if (!title.trim() || !targetDir.trim() || !task.trim()) {
      setFormError(t('topbar.formRequiredError'))
      return
    }
    setSubmitting(true)
    try {
      await onCreateSession({
        title: title.trim(),
        target_dir: targetDir.trim(),
        task: task.trim(),
        max_rounds: maxRounds,
        allowed_extra_dirs: extraDirs,
        language: locale,
      })
      setShowNewModal(false)
      setTitle('')
      setTargetDir('')
      setExtraDirs([])
      setExtraDirInput('')
      setShowExtraDirs(false)
    } catch (err) {
      setFormError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <header className="flex flex-col gap-2 border-b border-[#e6dfd8] bg-[#faf9f5] px-5 py-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#e6dfd8] bg-[#f5f0e8]">
              <RadialMark />
            </div>
            <div>
              <h1 className="font-serif text-xl font-normal leading-none tracking-[-0.02em] text-[#141413]">
                Cairensus
              </h1>
              <p className="mt-1 text-[11px] text-[#6c6a64]">
                {t('app.subtitle', { active: activeTeam.length, total: team.length })}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 text-xs text-[#141413]"
              title={t('topbar.languageLabel')}
            >
              <Globe className="h-3.5 w-3.5 text-[#6c6a64]" />
              <select
                aria-label={t('topbar.languageLabel')}
                value={locale}
                onChange={(e) => setLocale(e.target.value as LocaleCode)}
                className="bg-transparent text-xs font-medium text-[#141413] outline-none"
              >
                {SUPPORTED_LOCALES.map((loc) => (
                  <option key={loc.code} value={loc.code}>
                    {loc.nativeName}
                  </option>
                ))}
              </select>
            </label>

            <button
              onClick={onRefreshProviders}
              disabled={loadingProviders}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-3 text-xs font-medium text-[#141413] active:bg-[#efe9de] disabled:opacity-50"
              title={t('topbar.refreshTitle')}
            >
              <RefreshCw
                className={`h-3.5 w-3.5 text-[#6c6a64] ${loadingProviders ? 'animate-spin' : ''}`}
              />
              {t('topbar.refresh')}
            </button>

            <button
              onClick={openTeamModal}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-3 text-xs font-medium text-[#141413] active:bg-[#efe9de]"
            >
              <Settings2 className="h-3.5 w-3.5 text-[#6c6a64]" />
              {t('topbar.teamAndModel')}
            </button>

            <button
              onClick={() => setShowNewModal(true)}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#cc785c] px-4 text-xs font-medium text-white active:bg-[#a9583e]"
            >
              <Plus className="h-3.5 w-3.5" />
              {t('topbar.newReview')}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {team.map((member, idx) => {
            const pStatus = isBuiltinCli(member.provider)
              ? providers.find((p) => p.provider === member.provider)
              : undefined
            const enabled = member.enabled !== false
            const authOk = pStatus ? pStatus.authenticated : true
            return (
              <div
                key={`${member.codename}-${idx}`}
                className={`flex items-center gap-2 rounded-lg border px-2.5 py-1 text-[11px] transition ${
                  enabled
                    ? 'border-[#e6dfd8] bg-[#f5f0e8] text-[#141413]'
                    : 'border-dashed border-[#d9cfc2] bg-[#faf9f5] text-[#8e8b82] opacity-70'
                }`}
                title={
                  enabled
                    ? pStatus?.detail ?? `${member.provider} (${member.model ?? member.cli_command ?? t('topbar.unconfigured')})`
                    : t('topbar.passiveTooltip', { name: member.codename })
                }
              >
                <button
                  type="button"
                  onClick={() => onToggleMember(idx)}
                  className={`inline-flex items-center gap-1.5 rounded px-1 py-0.5 text-[10px] font-medium transition ${
                    enabled ? 'text-[#141413] hover:bg-[#efe9de]' : 'text-[#8e8b82] hover:bg-[#efe9de]'
                  }`}
                  title={enabled ? t('topbar.toggleDisable') : t('topbar.toggleEnable')}
                >
                  <span
                    className={`h-2 w-2 rounded-full ${
                      !enabled ? 'bg-[#b7afa4]' : authOk ? 'bg-[#3d8b4f]' : 'bg-[#c64545]'
                    }`}
                  />
                  <span className="font-medium">{member.codename}</span>
                </button>
                <span className="text-[#8e8b82]">/ {providerShortLabel(member.provider)}</span>
                {member.model && (
                  <span className="rounded bg-[#efe9de] px-1.5 py-0.5 font-mono text-[10px] text-[#3d3d3a]">
                    {member.model}
                    {member.effort ? ` · ${member.effort}` : ''}
                  </span>
                )}
                {!enabled && (
                  <span className="rounded bg-[#efe9de] px-1.5 py-0.5 text-[9px] font-medium uppercase text-[#8e8b82]">
                    {t('topbar.passive')}
                  </span>
                )}
                {enabled && pStatus && <QuotaBadges quota={pStatus.quota} />}
                {enabled && pStatus && !pStatus.authenticated && (
                  <button
                    onClick={() => onLoginProvider(pStatus.provider)}
                    className="ml-1 inline-flex items-center gap-1 rounded border border-[#c64545]/30 bg-[#fae8e8] px-1.5 py-0.5 text-[10px] font-medium text-[#9c2f2f]"
                  >
                    <KeyRound className="h-3 w-3" />
                    {t('topbar.login')}
                  </button>
                )}
              </div>
            )
          })}
          {providers.length > 0 && (
            <button
              type="button"
              onClick={onResetQuotaBaselines}
              className="rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 py-1 text-[10px] font-medium text-[#6c6a64] transition hover:bg-[#efe9de] hover:text-[#141413]"
              title={t('topbar.resetBaselineTitle')}
            >
              {t('topbar.resetBaseline')}
            </button>
          )}
        </div>
      </header>

      {showNewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#141413]/40 p-4 backdrop-blur-[2px]">
          <div className="w-full max-w-lg rounded-2xl border border-[#e6dfd8] bg-[#faf9f5] shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#e6dfd8] px-6 py-4">
              <h2 className="font-serif text-2xl font-normal tracking-tight text-[#141413]">
                {t('topbar.newModalTitle')}
              </h2>
              <button
                onClick={() => setShowNewModal(false)}
                className="flex h-8 w-8 items-center justify-center rounded-full border border-[#e6dfd8] bg-[#f5f0e8] text-[#3d3d3a]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-4 p-6">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#252523]">
                  {t('topbar.sessionTitle')}
                </label>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder={t('topbar.titlePlaceholder')}
                  className="h-10 w-full rounded-lg border border-[#e6dfd8] bg-[#fcfbf8] px-3 text-sm text-[#141413] outline-none placeholder:text-[#8e8b82] focus:border-[#cc785c] focus:ring-2 focus:ring-[#cc785c]/20"
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#252523]">
                  {t('topbar.folderLabel')}
                </label>
                <div className="flex gap-2">
                  <input
                    value={targetDir}
                    onChange={(e) => setTargetDir(e.target.value)}
                    placeholder="C:\Users\...\Projects\sample-repo"
                    className="h-10 min-w-0 flex-1 rounded-lg border border-[#e6dfd8] bg-[#fcfbf8] px-3 font-mono text-xs text-[#141413] outline-none placeholder:text-[#8e8b82] focus:border-[#cc785c] focus:ring-2 focus:ring-[#cc785c]/20"
                  />
                  <button
                    type="button"
                    disabled={pickingFolder}
                    onClick={handlePickFolder}
                    className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg border border-[#e6dfd8] bg-[#f5f0e8] px-3 text-xs font-medium text-[#141413] hover:bg-[#efe9de] disabled:opacity-50"
                    title={t('topbar.folderPickerTitle')}
                  >
                    <FolderOpen className="h-4 w-4 text-[#cc785c]" />
                    {pickingFolder ? t('topbar.opening') : t('topbar.browse')}
                  </button>
                </div>
                {recentFolders.length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {recentFolders.slice(0, 4).map((folder) => (
                      <button
                        key={folder}
                        type="button"
                        onClick={() => setTargetDir(folder)}
                        title={folder}
                        className="max-w-[180px] truncate rounded border border-[#e6dfd8] bg-[#f5f0e8] px-2 py-0.5 font-mono text-[10px] text-[#6c6a64] hover:bg-[#efe9de] hover:text-[#141413]"
                      >
                        {folder.split(/[\\/]/).pop() || folder}
                      </button>
                    ))}
                  </div>
                )}
                <div className="mt-2">
                  <button
                    type="button"
                    onClick={() => setShowExtraDirs((s) => !s)}
                    className="text-[11px] font-medium text-[#6c6a64] underline hover:text-[#141413]"
                  >
                    {showExtraDirs
                      ? t('topbar.hideExtraDirs')
                      : extraDirs.length > 0
                      ? t('topbar.addExtraDirsCount', { count: extraDirs.length })
                      : t('topbar.addExtraDirs')}
                  </button>
                  {showExtraDirs && (
                    <div className="mt-1.5 space-y-1.5 rounded-lg border border-[#e6dfd8] bg-[#f5f0e8] p-2.5">
                      <p className="text-[10px] text-[#6c6a64]">
                        {t('topbar.extraDirsHint')}
                      </p>
                      <div className="flex gap-1.5">
                        <input
                          value={extraDirInput}
                          onChange={(e) => setExtraDirInput(e.target.value)}
                          placeholder="C:\...\shared-lib"
                          className="h-8 min-w-0 flex-1 rounded border border-[#e6dfd8] bg-[#faf9f5] px-2 font-mono text-[11px] text-[#141413] outline-none focus:border-[#cc785c]"
                        />
                        <button
                          type="button"
                          onClick={() => {
                            const val = extraDirInput.trim()
                            if (val && !extraDirs.includes(val)) {
                              setExtraDirs((prev) => [...prev, val])
                            }
                            setExtraDirInput('')
                          }}
                          className="h-8 rounded border border-[#cc785c]/40 bg-[#f7e9e3] px-2.5 text-[10px] font-medium text-[#8c432b]"
                        >
                          {t('topbar.addBtn')}
                        </button>
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              const res = await api.pickFolder()
                              if (res.path && !extraDirs.includes(res.path)) {
                                setExtraDirs((prev) => [...prev, res.path!])
                              }
                            } catch {
                              // ignore
                            }
                          }}
                          className="h-8 rounded border border-[#e6dfd8] bg-[#faf9f5] px-2 text-[10px] font-medium text-[#141413]"
                        >
                          {t('topbar.browse')}
                        </button>
                      </div>
                      {extraDirs.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {extraDirs.map((d) => (
                            <span
                              key={d}
                              className="inline-flex items-center gap-1 rounded border border-[#2d7a6c]/35 bg-[#e5f1ee] px-2 py-0.5 font-mono text-[10px] text-[#1f5c51]"
                            >
                              {d.split(/[\\/]/).pop() || d}
                              <button
                                type="button"
                                onClick={() => setExtraDirs((prev) => prev.filter((x) => x !== d))}
                                className="text-[#9c2f2f]"
                              >
                                ×
                              </button>
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
              {auditProfiles.length > 0 && (
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-[#252523]">
                    {t('topbar.auditProfileLabel')}
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {auditProfiles.map((prof) => {
                      const active = selectedProfileId === prof.id
                      return (
                        <button
                          key={prof.id}
                          type="button"
                          title={prof.description}
                          onClick={() => {
                            setSelectedProfileId(prof.id)
                            if (prof.task) setTask(prof.task)
                          }}
                          className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                            active
                              ? 'border-[#cc785c] bg-[#f7e9e3] text-[#8c432b]'
                              : 'border-[#e6dfd8] bg-[#f5f0e8] text-[#3d3d3a] hover:bg-[#efe9de]'
                          }`}
                        >
                          {prof.label}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[#252523]">
                  {t('topbar.taskLabel')}
                </label>
                <textarea
                  rows={4}
                  value={task}
                  onChange={(e) => {
                    setSelectedProfileId('custom')
                    setTask(e.target.value)
                  }}
                  className="w-full rounded-lg border border-[#e6dfd8] bg-[#fcfbf8] px-3 py-2 text-xs leading-relaxed text-[#141413] outline-none focus:border-[#cc785c] focus:ring-2 focus:ring-[#cc785c]/20"
                />
              </div>
              <div className="flex items-center justify-between gap-4 rounded-xl border border-[#e6dfd8] bg-[#f5f0e8] px-4 py-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-[#252523]">
                    {t('topbar.maxRounds')}
                  </label>
                  <input
                    type="number"
                    min={3}
                    max={8}
                    value={maxRounds}
                    onChange={(e) => setMaxRounds(Number(e.target.value))}
                    className="h-9 w-24 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-3 text-sm text-[#141413] outline-none focus:border-[#cc785c]"
                  />
                </div>
                <div className="text-right text-[11px] leading-relaxed text-[#6c6a64]">
                  <span className="font-medium text-[#252523]">
                    {t('topbar.activeTeamSummary', {
                      count: activeTeam.length,
                      names: activeTeam.map((m) => m.codename).join(' · '),
                    })}
                  </span>
                  <br />
                  {activeTeam.length === 1
                    ? t('topbar.soloTeamHint')
                    : t('topbar.neutralCodenamesHint')}
                </div>
              </div>
              {formError && (
                <p className="rounded-lg border border-[#c64545]/35 bg-[#fae8e8] px-3 py-2 text-xs text-[#9c2f2f]">
                  {formError}
                </p>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowNewModal(false)}
                  className="h-10 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-4 text-xs font-medium text-[#141413] active:bg-[#efe9de]"
                >
                  {t('topbar.cancel')}
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="h-10 rounded-lg bg-[#cc785c] px-5 text-xs font-medium text-white active:bg-[#a9583e] disabled:bg-[#e6dfd8] disabled:text-[#6c6a64]"
                >
                  {submitting ? t('topbar.creating') : t('topbar.createSession')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {showTeamModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#141413]/40 p-4 backdrop-blur-[2px]">
          <div className="flex max-h-[90vh] w-full max-w-3xl flex-col rounded-2xl border border-[#e6dfd8] bg-[#faf9f5] shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#e6dfd8] px-6 py-4">
              <div>
                <h2 className="font-serif text-2xl font-normal tracking-tight text-[#141413]">
                  {t('topbar.teamModalTitle')}
                </h2>
                <p className="mt-0.5 text-[11px] text-[#6c6a64]">
                  {t('topbar.teamModalDesc')}
                </p>
              </div>
              <button
                onClick={() => setShowTeamModal(false)}
                className="flex h-8 w-8 items-center justify-center rounded-full border border-[#e6dfd8] bg-[#f5f0e8] text-[#3d3d3a]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-3 overflow-y-auto p-6">
              {draftTeam.map((member, idx) => {
                const status = isBuiltinCli(member.provider)
                  ? providers.find((p) => p.provider === member.provider)
                  : undefined
                const enabled = member.enabled !== false
                const testState = testResults[idx]
                return (
                  <div
                    key={idx}
                    className={`space-y-3 rounded-xl border p-4 transition ${
                      enabled
                        ? 'border-[#e6dfd8] bg-[#f5f0e8]'
                        : 'border-dashed border-[#d9cfc2] bg-[#faf9f5] opacity-80'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[#141413]">
                        <input
                          type="checkbox"
                          checked={enabled}
                          onChange={(e) => updateMember(idx, { enabled: e.target.checked })}
                          className="h-4 w-4 accent-[#cc785c]"
                        />
                        <span>{enabled ? t('topbar.active') : t('topbar.passive')}</span>
                      </label>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleTestMember(idx)}
                          className="inline-flex h-7 items-center gap-1 rounded-md border border-[#e6dfd8] bg-[#faf9f5] px-2.5 text-[10px] font-medium text-[#141413] hover:bg-[#efe9de]"
                        >
                          {t('topbar.testBtn')}
                        </button>
                        <button
                          type="button"
                          disabled={draftTeam.length <= 1}
                          onClick={() => handleDeleteMember(idx)}
                          className="inline-flex h-7 items-center gap-1 rounded-md border border-[#c64545]/30 bg-[#fae8e8] px-2 text-[10px] font-medium text-[#9c2f2f] disabled:opacity-40"
                          title={t('topbar.deleteMemberTitle')}
                        >
                          <Trash2 className="h-3 w-3" />
                          {t('topbar.deleteBtn')}
                        </button>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-4">
                      <div>
                        <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                          {t('topbar.codenameLabel')}
                        </label>
                        <input
                          value={member.codename}
                          onChange={(e) => updateMember(idx, { codename: e.target.value })}
                          className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                        />
                      </div>
                      <div>
                        <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                          {t('topbar.providerTypeLabel')}
                        </label>
                        <select
                          value={member.provider}
                          onChange={(e) => {
                            const nextKind = e.target.value as ProviderKind
                            updateMember(idx, {
                              provider: nextKind,
                              api_key_env:
                                nextKind === 'openai_api'
                                  ? 'OPENAI_API_KEY'
                                  : nextKind === 'anthropic_api'
                                  ? 'ANTHROPIC_API_KEY'
                                  : nextKind === 'gemini_api'
                                  ? 'GEMINI_API_KEY'
                                  : null,
                            })
                          }}
                          className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2 text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                        >
                          {PROVIDER_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {t(opt.key)}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                          {t('topbar.modelLabel')}
                        </label>
                        <input
                          list={`models-${member.provider}-${idx}`}
                          value={member.model ?? ''}
                          placeholder={isApiProvider(member.provider) ? 'gpt-4.1 / gemini-2.5-pro' : t('topbar.defaultOption')}
                          onChange={(e) => updateMember(idx, { model: e.target.value || null })}
                          className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 font-mono text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                        />
                        <datalist id={`models-${member.provider}-${idx}`}>
                          {(status?.model_hints ?? []).filter(Boolean).map((hint) => (
                            <option key={hint} value={hint} />
                          ))}
                        </datalist>
                      </div>
                      <div>
                        <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                          {t('topbar.effortLabel')}
                        </label>
                        <select
                          value={member.effort ?? ''}
                          onChange={(e) => updateMember(idx, { effort: e.target.value || null })}
                          className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2 text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                        >
                          <option value="">{t('topbar.defaultOption')}</option>
                          <option value="low">low</option>
                          <option value="medium">medium</option>
                          <option value="high">high</option>
                          <option value="xhigh">xhigh</option>
                        </select>
                      </div>
                    </div>

                    {member.provider === 'custom_cli' && (
                      <div className="grid grid-cols-1 gap-2.5 border-t border-[#e6dfd8] pt-3 sm:grid-cols-2">
                        <div>
                          <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                            {t('topbar.cliCommandLabel')}
                          </label>
                          <input
                            value={member.cli_command ?? ''}
                            placeholder={t('topbar.cliCommandPlaceholder')}
                            onChange={(e) => updateMember(idx, { cli_command: e.target.value })}
                            className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 font-mono text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                          />
                        </div>
                        <div>
                          <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                            {t('topbar.cliArgsLabel')}
                          </label>
                          <input
                            value={(member.cli_args ?? []).join(' ')}
                            placeholder="-p {prompt}"
                            onChange={(e) =>
                              updateMember(idx, {
                                cli_args: e.target.value.split(/\s+/).filter(Boolean),
                              })
                            }
                            className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 font-mono text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                          />
                        </div>
                      </div>
                    )}

                    {isApiProvider(member.provider) && (
                      <div className="space-y-2.5 border-t border-[#e6dfd8] pt-3">
                        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                          <div>
                            <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                              {t('topbar.baseUrlLabel')}
                            </label>
                            <input
                              value={member.api_base_url ?? ''}
                              placeholder="http://127.0.0.1:11434/v1"
                              onChange={(e) => updateMember(idx, { api_base_url: e.target.value || null })}
                              className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 font-mono text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                            />
                          </div>
                          <div>
                            <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                              {t('topbar.envVarLabel')}
                            </label>
                            <input
                              value={member.api_key_env ?? ''}
                              placeholder="OPENAI_API_KEY"
                              onChange={(e) => updateMember(idx, { api_key_env: e.target.value || null })}
                              className="h-9 w-full rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2.5 font-mono text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                            />
                          </div>
                          <div>
                            <label className="mb-1 block text-[10px] font-medium uppercase tracking-[0.1em] text-[#6c6a64]">
                              {t('topbar.savedApiKeyLabel')}
                            </label>
                            <div className="flex gap-1.5">
                              <select
                                value={member.api_key_id ?? ''}
                                onChange={(e) => updateMember(idx, { api_key_id: e.target.value || null })}
                                className="h-9 min-w-0 flex-1 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-2 text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                              >
                                <option value="">{t('topbar.useEnvOption')}</option>
                                {apiKeys.map((k) => (
                                  <option key={k.id} value={k.id}>
                                    {k.label} ({k.masked})
                                  </option>
                                ))}
                              </select>
                              <button
                                type="button"
                                onClick={() => setKeyFormIdx(keyFormIdx === idx ? null : idx)}
                                className="inline-flex h-9 items-center gap-1 rounded-lg border border-[#cc785c]/40 bg-[#f7e9e3] px-2.5 text-[10px] font-medium text-[#8c432b]"
                                title={t('topbar.saveNewKeyTitle')}
                              >
                                <KeyRound className="h-3 w-3" />+
                              </button>
                            </div>
                          </div>
                        </div>

                        {keyFormIdx === idx && (
                          <div className="flex flex-wrap items-end gap-2 rounded-lg border border-[#cc785c]/30 bg-[#faf9f5] p-3">
                            <div className="min-w-[140px] flex-1">
                              <label className="mb-1 block text-[10px] font-medium text-[#6c6a64]">
                                {t('topbar.keyLabelField')}
                              </label>
                              <input
                                value={newKeyLabel}
                                onChange={(e) => setNewKeyLabel(e.target.value)}
                                placeholder={t('topbar.keyLabelPlaceholder')}
                                className="h-8 w-full rounded border border-[#e6dfd8] bg-[#fcfbf8] px-2 text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                              />
                            </div>
                            <div className="min-w-[180px] flex-[2]">
                              <label className="mb-1 block text-[10px] font-medium text-[#6c6a64]">
                                {t('topbar.secretKeyLabel')}
                              </label>
                              <input
                                type="password"
                                value={newKeySecret}
                                onChange={(e) => setNewKeySecret(e.target.value)}
                                placeholder="sk-..."
                                className="h-8 w-full rounded border border-[#e6dfd8] bg-[#fcfbf8] px-2 font-mono text-xs text-[#141413] outline-none focus:border-[#cc785c]"
                              />
                            </div>
                            <button
                              type="button"
                              disabled={savingKey || !newKeyLabel.trim() || !newKeySecret.trim()}
                              onClick={() => handleSaveNewApiKey(idx)}
                              className="h-8 rounded bg-[#cc785c] px-3 text-[11px] font-medium text-white disabled:opacity-50"
                            >
                              {savingKey ? t('topbar.saving') : t('topbar.saveKeyBtn')}
                            </button>
                          </div>
                        )}
                      </div>
                    )}

                    {testState && (
                      <div
                        className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                          testState.loading
                            ? 'border-[#e6dfd8] bg-[#faf9f5] text-[#6c6a64]'
                            : testState.ok
                            ? 'border-[#5db872]/40 bg-[#e6f3e9] text-[#286336]'
                            : 'border-[#c64545]/35 bg-[#fae8e8] text-[#9c2f2f]'
                        }`}
                      >
                        {!testState.loading &&
                          (testState.ok ? (
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 shrink-0" />
                          ))}
                        <span>{testState.detail}</span>
                      </div>
                    )}
                  </div>
                )
              })}

              {apiKeys.length > 0 && (
                <div className="rounded-xl border border-[#e6dfd8] bg-[#faf9f5] p-3">
                  <div className="mb-2 text-[10px] font-medium uppercase tracking-[0.12em] text-[#6c6a64]">
                    {t('topbar.savedKeysTitle')}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {apiKeys.map((k) => (
                      <div
                        key={k.id}
                        className="inline-flex items-center gap-2 rounded-lg border border-[#e6dfd8] bg-[#f5f0e8] px-2.5 py-1 text-[11px]"
                      >
                        <span className="font-medium text-[#141413]">{k.label}</span>
                        <code className="font-mono text-[10px] text-[#6c6a64]">{k.masked}</code>
                        <button
                          type="button"
                          onClick={() => {
                            onDeleteApiKey(k.id)
                            setDraftTeam((prev) =>
                              prev.map((m) =>
                                m.api_key_id === k.id ? { ...m, api_key_id: null } : m
                              )
                            )
                          }}
                          className="text-[#9c2f2f] hover:opacity-80"
                          title={t('topbar.deleteKeyTitle')}
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {discoveredClis !== null && (
                <div className="space-y-2 rounded-xl border border-[#2d7a6c]/35 bg-[#e5f1ee]/50 p-3.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-medium text-[#1f5c51]">
                      {t('topbar.discoveredClisTitle', { count: discoveredClis.length })}
                    </span>
                    <button
                      type="button"
                      onClick={() => setDiscoveredClis(null)}
                      className="text-[10px] font-medium text-[#1f5c51] underline"
                    >
                      {t('app.close')}
                    </button>
                  </div>
                  {discoveredClis.length === 0 ? (
                    <p className="text-[11px] text-[#6c6a64]">
                      {t('topbar.noClisFound')}
                    </p>
                  ) : (
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {discoveredClis.map((cli) => (
                        <div
                          key={cli.id}
                          className="flex flex-col justify-between gap-2 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] p-2.5 text-[11px]"
                        >
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center justify-between gap-1.5">
                              <span className="font-semibold text-[#141413]">{cli.name}</span>
                              <div className="flex items-center gap-1">
                                <span
                                  className={`rounded px-1.5 py-0.5 text-[9px] font-medium ${
                                    cli.read_only_verified
                                      ? 'bg-[#e6f3e9] text-[#286336]'
                                      : 'bg-[#f6ead9] text-[#8c5718]'
                                  }`}
                                >
                                  {cli.read_only_verified
                                    ? t('topbar.readOnlyVerified')
                                    : t('topbar.verifyReadOnlyFlag')}
                                </span>
                                <span className="rounded bg-[#efe9de] px-1.5 py-0.5 font-mono text-[9px] text-[#3d3d3a]">
                                  {providerShortLabel(cli.suggested_provider)}
                                </span>
                              </div>
                            </div>
                            <p className="mt-0.5 text-[10px] text-[#6c6a64]">{cli.description}</p>
                            <p className="mt-1 truncate font-mono text-[9px] text-[#8e8b82]" title={cli.binary_path}>
                              {cli.binary_path}
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleAddDiscoveredCli(cli)}
                            className="inline-flex h-7 items-center justify-center gap-1 rounded-md border border-[#2d7a6c]/40 bg-[#e5f1ee] px-2 text-[10px] font-medium text-[#1f5c51] hover:bg-[#d5e9e4]"
                          >
                            <Plus className="h-3 w-3" />
                            {t('topbar.selectAndAdd')}
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {teamError && (
                <p className="rounded-lg border border-[#c64545]/35 bg-[#fae8e8] px-3 py-2 text-xs text-[#9c2f2f]">
                  {teamError}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#e6dfd8] bg-[#f5f0e8] px-6 py-4">
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={discoveringClis}
                  onClick={handleDiscoverClis}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#2d7a6c]/40 bg-[#e5f1ee] px-3 text-xs font-medium text-[#1f5c51] hover:bg-[#d5e9e4] disabled:opacity-50"
                >
                  <Search className="h-3.5 w-3.5" />
                  {discoveringClis ? t('topbar.scanning') : t('topbar.scanClisBtn')}
                </button>
                <button
                  type="button"
                  onClick={handleAddCliMember}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-3 text-xs font-medium text-[#141413] hover:bg-[#efe9de]"
                >
                  <Terminal className="h-3.5 w-3.5 text-[#cc785c]" />
                  {t('topbar.addCliBtn')}
                </button>
                <button
                  type="button"
                  onClick={handleAddApiMember}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-3 text-xs font-medium text-[#141413] hover:bg-[#efe9de]"
                >
                  <KeyRound className="h-3.5 w-3.5 text-[#2d7a6c]" />
                  {t('topbar.addApiBtn')}
                </button>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setShowTeamModal(false)}
                  className="h-9 rounded-lg border border-[#e6dfd8] bg-[#faf9f5] px-4 text-xs font-medium text-[#141413] active:bg-[#efe9de]"
                >
                  {t('topbar.cancel')}
                </button>
                <button
                  type="button"
                  disabled={savingTeam}
                  onClick={handleSaveTeam}
                  className="h-9 rounded-lg bg-[#cc785c] px-5 text-xs font-medium text-white active:bg-[#a9583e] disabled:opacity-50"
                >
                  {savingTeam ? t('topbar.saving') : t('topbar.saveTeam')}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
