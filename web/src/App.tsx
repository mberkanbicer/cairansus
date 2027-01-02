import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { useI18n } from './i18n'
import { BlackboardFeed } from './components/BlackboardFeed'
import { OutputPanel } from './components/OutputPanel'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import type {
  AgentPersona,
  LiveAgentState,
  ProviderKind,
  ProviderStatus,
  SavedApiKey,
  SessionDetail,
  SessionSummary,
} from './types'

const DEFAULT_TEAM: AgentPersona[] = [
  { codename: 'Atlas', provider: 'claude', model: 'claude-opus-5-6', effort: 'medium', enabled: true },
  { codename: 'Nova', provider: 'codex', model: 'gpt-6.3-astra', effort: 'medium', enabled: true },
  { codename: 'Orion', provider: 'agy', model: 'gemini-4-neon-medium', effort: 'medium', enabled: true },
]

const TEAM_STORAGE_KEY = 'consensus.team.v1'

function loadSavedTeam(): AgentPersona[] {
  try {
    const raw = localStorage.getItem(TEAM_STORAGE_KEY)
    if (!raw) return DEFAULT_TEAM
    const parsed = JSON.parse(raw)
    if (Array.isArray(parsed) && parsed.length > 0) {
      return parsed.map((item, idx) => ({
        codename:
          typeof item?.codename === 'string' && item.codename.trim()
            ? item.codename.trim()
            : `Agent-${idx + 1}`,
        provider: (item?.provider ?? 'claude') as ProviderKind,
        model: typeof item?.model === 'string' && item.model.trim() ? item.model.trim() : null,
        effort: typeof item?.effort === 'string' && item.effort.trim() ? item.effort.trim() : null,
        enabled: item?.enabled !== false,
        cli_command: typeof item?.cli_command === 'string' ? item.cli_command : null,
        cli_args: Array.isArray(item?.cli_args) ? item.cli_args : [],
        api_base_url: typeof item?.api_base_url === 'string' ? item.api_base_url : null,
        api_key_env: typeof item?.api_key_env === 'string' ? item.api_key_env : null,
        api_key_id: typeof item?.api_key_id === 'string' ? item.api_key_id : null,
      }))
    }
  } catch {
    // ignore storage errors
  }
  return DEFAULT_TEAM
}

export function App() {
  const { t } = useI18n()
  const [providers, setProviders] = useState<ProviderStatus[]>([])
  const [loadingProviders, setLoadingProviders] = useState(false)
  const [team, setTeam] = useState<AgentPersona[]>(() => loadSavedTeam())
  const [apiKeys, setApiKeys] = useState<SavedApiKey[]>([])
  const [sessions, setSessions] = useState<SessionSummary[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null)
  const [detail, setDetail] = useState<SessionDetail | null>(null)
  const [liveAgents, setLiveAgents] = useState<LiveAgentState[]>([])
  const [busy, setBusy] = useState(false)
  const [banner, setBanner] = useState<string | null>(null)
  const [openNewSignal, setOpenNewSignal] = useState(0)
  const [openTeamSignal, setOpenTeamSignal] = useState(0)

  const refreshTeam = useCallback(async () => {
    try {
      const res = await api.getTeam()
      if (Array.isArray(res.team) && res.team.length > 0) {
        setTeam(res.team)
        try {
          localStorage.setItem(TEAM_STORAGE_KEY, JSON.stringify(res.team))
        } catch {
          // ignore
        }
      }
    } catch {
      // keep local/default team
    }
  }, [])

  const refreshApiKeys = useCallback(async () => {
    try {
      const res = await api.listApiKeys()
      setApiKeys(res.keys)
    } catch {
      // ignore
    }
  }, [])

  const handleTeamChange = useCallback(async (nextTeam: AgentPersona[]) => {
    try {
      const res = await api.saveTeam(nextTeam)
      setTeam(res.team)
      try {
        localStorage.setItem(TEAM_STORAGE_KEY, JSON.stringify(res.team))
      } catch {
        // ignore storage errors
      }
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
      throw err
    }
  }, [])

  const handleToggleMember = useCallback(
    async (index: number) => {
      const current = team[index]
      if (!current) return
      const isEnabled = current.enabled !== false
      const activeCount = team.filter((m) => m.enabled !== false).length
      if (isEnabled && activeCount <= 1) {
        setBanner(t('app.minOneActive'))
        return
      }
      const next = team.map((m, i) => (i === index ? { ...m, enabled: !isEnabled } : m))
      await handleTeamChange(next)
    },
    [team, handleTeamChange, t]
  )

  const handleCreateApiKey = useCallback(async (label: string, secret: string) => {
    const res = await api.saveApiKey(label, secret)
    await refreshApiKeys()
    return res.key
  }, [refreshApiKeys])

  const handleDeleteApiKey = useCallback(async (id: string) => {
    await api.deleteApiKey(id)
    await refreshApiKeys()
  }, [refreshApiKeys])

  const refreshProviders = useCallback(async () => {
    setLoadingProviders(true)
    try {
      const res = await api.getProviders()
      setProviders(res.providers)
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
    } finally {
      setLoadingProviders(false)
    }
  }, [])

  const refreshSessions = useCallback(async () => {
    const res = await api.listSessions()
    setSessions(res.sessions)
    setSelectedId((prev) => prev ?? (res.sessions[0]?.id ?? null))
  }, [])

  const refreshDetail = useCallback(async (id: string) => {
    const res = await api.getSession(id)
    setDetail(res)
    setLiveAgents(res.live_agents ?? [])
  }, [])

  useEffect(() => {
    refreshProviders()
    refreshSessions()
    refreshTeam()
    refreshApiKeys()
  }, [refreshProviders, refreshSessions, refreshTeam, refreshApiKeys])

  useEffect(() => {
    setSelectedItemId(null)
    if (!selectedId) {
      setDetail(null)
      setLiveAgents([])
      return
    }
    refreshDetail(selectedId).catch((err) => setBanner(String(err)))

    let connectedOnce = false
    const es = new EventSource(`/api/sessions/${selectedId}/events`)
    es.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data)
        if (msg.type === 'connected') {
          if (connectedOnce) {
            refreshDetail(selectedId).catch(() => {})
            refreshSessions().catch(() => {})
          }
          connectedOnce = true
        } else if (msg.type === 'agent_started') {
          const state = msg.data?.live_state as LiveAgentState | undefined
          if (state) {
            setLiveAgents((prev) => {
              const filtered = prev.filter(
                (item) =>
                  item.codename !== state.codename &&
                  item.round_number === state.round_number &&
                  item.phase === state.phase &&
                  item.round_type === state.round_type
              )
              return [...filtered, state]
            })
          }
        } else if (msg.type === 'agent_progress') {
          const d = msg.data
          if (d?.codename) {
            setLiveAgents((prev) =>
              prev.map((item) => {
                if (item.codename !== d.codename) return item
                const nextEvents = [
                  ...item.recent_events,
                  {
                    timestamp: d.timestamp ?? msg.timestamp ?? new Date().toISOString(),
                    kind: d.kind ?? 'status',
                    summary: d.summary ?? '',
                    detail: d.detail ?? null,
                  },
                ].slice(-12)
                return {
                  ...item,
                  last_summary: d.summary ?? item.last_summary,
                  last_kind: d.kind ?? item.last_kind,
                  step_count: typeof d.step_count === 'number' ? d.step_count : item.step_count,
                  recent_events: nextEvents,
                }
              })
            )
          }
        } else if (msg.type === 'agent_completed' || msg.type === 'agent_failed') {
          const state = msg.data?.live_state as LiveAgentState | undefined
          if (state) {
            setLiveAgents((prev) => {
              const exists = prev.some((item) => item.codename === state.codename)
              if (exists) {
                return prev.map((item) => (item.codename === state.codename ? state : item))
              }
              return [...prev, state]
            })
          }
          refreshDetail(selectedId).catch(() => {})
        } else if (
          msg.type === 'round_completed' ||
          msg.type === 'session_updated' ||
          msg.type === 'artifact_ready' ||
          msg.type === 'note_added'
        ) {
          refreshDetail(selectedId).catch(() => {})
          refreshSessions().catch(() => {})
        } else if (msg.type === 'quotas_updated') {
          const quotas = msg.data?.quotas as Record<string, ProviderStatus['quota']> | undefined
          if (quotas) {
            setProviders((prev) =>
              prev.map((p) => ({
                ...p,
                quota: quotas[p.provider] ?? p.quota,
              }))
            )
          }
        } else if (msg.type === 'error') {
          setBanner(msg.data?.message ?? t('app.errorFallback'))
          refreshDetail(selectedId).catch(() => {})
        }
      } catch {
        // ignore malformed keepalive
      }
    }
    return () => {
      es.close()
    }
  }, [selectedId, refreshDetail, refreshSessions, t])

  const handleLogin = async (provider: ProviderKind) => {
    try {
      const res = await api.loginProvider(provider)
      setBanner(res.message)
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
    }
  }

  const handleResetQuotaBaselines = async () => {
    try {
      const res = await api.resetQuotaBaselines()
      setProviders((prev) =>
        prev.map((p) => ({
          ...p,
          quota: res.quotas[p.provider] ?? p.quota,
        }))
      )
      setBanner(t('app.baselineResetBanner'))
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
    }
  }

  const handleCreateSession = async (data: {
    title: string
    target_dir: string
    task: string
    max_rounds: number
    allowed_extra_dirs?: string[]
    language?: string
  }) => {
    const res = await api.createSession({ ...data, team })
    await refreshSessions()
    setSelectedId(res.session.id)
    setBanner(null)
  }

  const handleDeleteSession = async (id: string) => {
    await api.deleteSession(id)
    const res = await api.listSessions()
    setSessions(res.sessions)
    if (selectedId === id) {
      const nextId = res.sessions[0]?.id ?? null
      setSelectedId(nextId)
      if (!nextId) setDetail(null)
    }
  }

  const handleAction = async (
    action:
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
      | 'clear',
    scribeCodename?: string | null
  ) => {
    if (!selectedId) return
    setBusy(true)
    setBanner(null)
    if (action === 'clear' || action === 'restart' || action === 'restart-phase') {
      setLiveAgents([])
    }
    try {
      if (
        action === 'synthesize-report' ||
        action === 'synthesize-plan' ||
        action === 'synthesize-playbook'
      ) {
        await api.synthesize(selectedId, action, scribeCodename)
      } else {
        await api.triggerAction(selectedId, action)
      }
      await refreshDetail(selectedId)
      await refreshSessions()
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const handleRetryEntry = async (entryId: number) => {
    if (!selectedId) return
    setBusy(true)
    setBanner(null)
    try {
      await api.retryEntry(selectedId, entryId)
      await refreshDetail(selectedId)
      await refreshSessions()
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const handleToggleSessionMember = async (codename: string) => {
    if (!detail) return
    const currentTeam = detail.session.team
    const target = currentTeam.find((m) => m.codename.toLowerCase() === codename.toLowerCase())
    if (!target) return
    const currentlyEnabled = target.enabled !== false
    const activeCount = currentTeam.filter((m) => m.enabled !== false).length
    if (currentlyEnabled && activeCount <= 1) {
      setBanner(t('app.minOneActive'))
      return
    }
    const nextTeam = currentTeam.map((m) =>
      m.codename.toLowerCase() === codename.toLowerCase()
        ? { ...m, enabled: !currentlyEnabled }
        : m
    )
    setBusy(true)
    setBanner(null)
    try {
      await api.updateSessionTeam(detail.session.id, nextTeam)
      await refreshDetail(detail.session.id)
      await refreshSessions()
      setBanner(
        currentlyEnabled
          ? t('app.memberDisabledBanner', { name: target.codename })
          : t('app.memberEnabledBanner', { name: target.codename })
      )
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  const handleAddNote = async (content: string) => {
    if (!selectedId) return
    await api.addNote(selectedId, content)
    await refreshDetail(selectedId)
  }

  const handleSelectAlternative = async (
    topicId: string,
    label: string,
    description: string
  ) => {
    await handleAddNote(t('app.decisionNote', { topicId, label, description }))
  }

  const handleToggleItem = (id: string) => {
    setSelectedItemId((prev) => (prev === id ? null : id))
  }

  const handleStartPlanning = async (
    answers: Array<{ question: string; answer: string }>,
    extraGuidance?: string
  ) => {
    if (!selectedId) return
    setBusy(true)
    setBanner(null)
    try {
      await api.startPlanning(selectedId, answers, extraGuidance)
      await refreshDetail(selectedId)
      await refreshSessions()
    } catch (err) {
      setBanner(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#faf9f5] text-[#141413]">
      <TopBar
        providers={providers}
        loadingProviders={loadingProviders}
        team={team}
        apiKeys={apiKeys}
        onRefreshProviders={refreshProviders}
        onResetQuotaBaselines={handleResetQuotaBaselines}
        onLoginProvider={handleLogin}
        onTeamChange={handleTeamChange}
        onToggleMember={handleToggleMember}
        onCreateApiKey={handleCreateApiKey}
        onDeleteApiKey={handleDeleteApiKey}
        onCreateSession={handleCreateSession}
        openNewSignal={openNewSignal}
        openTeamSignal={openTeamSignal}
      />

      {banner && (
        <div className="flex items-center justify-between border-b border-[#cc785c]/30 bg-[#f7e9e3] px-5 py-2 text-xs text-[#8c432b]">
          <span>{banner}</span>
          <button onClick={() => setBanner(null)} className="font-medium underline">
            {t('app.close')}
          </button>
        </div>
      )}

      <main className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <Sidebar
          sessions={sessions}
          selectedId={selectedId}
          detail={detail}
          selectedItemId={selectedItemId}
          onSelectItem={handleToggleItem}
          onSelect={setSelectedId}
          onDelete={handleDeleteSession}
        />

        {detail ? (
          <>
            <div className="min-w-0 flex-1">
              <BlackboardFeed
                detail={detail}
                liveAgents={liveAgents}
                selectedItemId={selectedItemId}
                onClearItemFilter={() => setSelectedItemId(null)}
                onSelectAlternative={handleSelectAlternative}
                onRetryEntry={handleRetryEntry}
                onToggleSessionMember={handleToggleSessionMember}
              />
            </div>
            <OutputPanel
              detail={detail}
              busy={busy}
              onAction={handleAction}
              onStartPlanning={handleStartPlanning}
              onAddNote={handleAddNote}
              onToggleSessionMember={handleToggleSessionMember}
            />
          </>
        ) : (
          <div className="flex flex-1 flex-col items-center justify-center bg-[#faf9f5] p-10 text-center">
            <h2 className="font-serif text-4xl font-normal tracking-[-0.02em] text-[#141413]">
              {t('app.emptyTitle')}
            </h2>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-[#6c6a64]">
              {t('app.emptyDesc')}
            </p>
            <div className="mt-6 flex flex-wrap items-center justify-center gap-2.5">
              <button
                type="button"
                onClick={() => setOpenNewSignal((n) => n + 1)}
                className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-[#cc785c] px-5 text-xs font-medium text-white active:bg-[#a9583e]"
              >
                + {t('topbar.newReview')}
              </button>
              <button
                type="button"
                onClick={() => setOpenTeamSignal((n) => n + 1)}
                className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-[#e6dfd8] bg-[#f5f0e8] px-4 text-xs font-medium text-[#141413] hover:bg-[#efe9de]"
              >
                {t('topbar.teamAndModel')}
              </button>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}

export default App
