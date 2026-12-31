import type {
  AgentPersona,
  AuditProfile,
  DiscoveredCli,
  PrescanSummary,
  ProviderKind,
  ProviderStatus,
  SavedApiKey,
  SessionComparison,
  SessionDetail,
  SessionSummary,
} from './types'

const jsonHeaders = { 'Content-Type': 'application/json' }

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = `HTTP ${res.status}`
    try {
      const data = await res.json()
      if (data?.detail) message = data.detail
    } catch {
      // ignore json error
    }
    throw new Error(message)
  }
  return res.json() as Promise<T>
}

export const api = {
  async getProviders(): Promise<{ providers: ProviderStatus[] }> {
    return handleResponse(await fetch('/api/providers/status'))
  },
  async loginProvider(provider: ProviderKind): Promise<{ provider: string; message: string }> {
    return handleResponse(
      await fetch(`/api/providers/${provider}/login`, { method: 'POST' })
    )
  },
  async resetQuotaBaselines(): Promise<{ quotas: Record<string, ProviderStatus['quota']> }> {
    return handleResponse(
      await fetch('/api/providers/quotas/reset-baseline', { method: 'POST' })
    )
  },
  async getTeam(): Promise<{ team: AgentPersona[] }> {
    return handleResponse(await fetch('/api/team'))
  },
  async saveTeam(team: AgentPersona[]): Promise<{ team: AgentPersona[] }> {
    return handleResponse(
      await fetch('/api/team', {
        method: 'PUT',
        headers: jsonHeaders,
        body: JSON.stringify({ team }),
      })
    )
  },
  async testTeamMember(
    member: AgentPersona
  ): Promise<{ authenticated: boolean; detail: string; binary_path: string | null }> {
    return handleResponse(
      await fetch('/api/team/test-member', {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify(member),
      })
    )
  },
  async listApiKeys(): Promise<{ keys: SavedApiKey[] }> {
    return handleResponse(await fetch('/api/keys'))
  },
  async saveApiKey(label: string, secret: string): Promise<{ key: SavedApiKey }> {
    return handleResponse(
      await fetch('/api/keys', {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ label, secret }),
      })
    )
  },
  async deleteApiKey(id: string): Promise<void> {
    await handleResponse(await fetch(`/api/keys/${id}`, { method: 'DELETE' }))
  },
  async discoverClis(): Promise<{ clis: DiscoveredCli[] }> {
    return handleResponse(await fetch('/api/providers/discover-clis'))
  },
  async getAuditProfiles(lang = 'tr'): Promise<{ profiles: AuditProfile[] }> {
    return handleResponse(
      await fetch(`/api/audit-profiles?lang=${encodeURIComponent(lang)}`)
    )
  },
  async getSessionPrescan(id: string): Promise<{ prescan: PrescanSummary }> {
    return handleResponse(await fetch(`/api/sessions/${id}/prescan`))
  },
  async pickFolder(): Promise<{ path: string | null; cancelled: boolean }> {
    return handleResponse(await fetch('/api/fs/pick-folder', { method: 'POST' }))
  },
  async getRecentFolders(): Promise<{ folders: string[] }> {
    return handleResponse(await fetch('/api/fs/recent-folders'))
  },
  async compareSession(id: string): Promise<SessionComparison> {
    return handleResponse(await fetch(`/api/sessions/${id}/compare`))
  },
  async retryEntry(sessionId: string, entryId: number): Promise<void> {
    await handleResponse(
      await fetch(`/api/sessions/${sessionId}/entries/${entryId}/retry`, { method: 'POST' })
    )
  },
  async synthesize(
    sessionId: string,
    kind: 'synthesize-report' | 'synthesize-plan' | 'synthesize-playbook',
    scribeCodename?: string | null
  ): Promise<void> {
    await handleResponse(
      await fetch(`/api/sessions/${sessionId}/${kind}`, {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ scribe_codename: scribeCodename ?? null }),
      })
    )
  },
  async listSessions(): Promise<{ sessions: SessionSummary[] }> {
    return handleResponse(await fetch('/api/sessions'))
  },
  async createSession(input: {
    title: string
    target_dir: string
    task: string
    max_rounds: number
    team: AgentPersona[]
    allowed_extra_dirs?: string[]
    language?: string
  }): Promise<{ session: SessionSummary }> {
    return handleResponse(
      await fetch('/api/sessions', {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify(input),
      })
    )
  },
  async getSession(id: string): Promise<SessionDetail> {
    return handleResponse(await fetch(`/api/sessions/${id}`))
  },
  async deleteSession(id: string): Promise<void> {
    await handleResponse(await fetch(`/api/sessions/${id}`, { method: 'DELETE' }))
  },
  async updateSessionTeam(
    sessionId: string,
    team: AgentPersona[]
  ): Promise<{ session: SessionSummary }> {
    return handleResponse(
      await fetch(`/api/sessions/${sessionId}/team`, {
        method: 'PUT',
        headers: jsonHeaders,
        body: JSON.stringify({ team }),
      })
    )
  },
  async addNote(id: string, content: string): Promise<void> {
    await handleResponse(
      await fetch(`/api/sessions/${id}/notes`, {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({ content }),
      })
    )
  },
  async triggerAction(
    id: string,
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
      | 'clear'
  ): Promise<void> {
    await handleResponse(
      await fetch(`/api/sessions/${id}/${action}`, { method: 'POST' })
    )
  },
  async startPlanning(
    id: string,
    openQuestionAnswers: Array<{ question: string; answer: string }>,
    extraGuidance?: string
  ): Promise<void> {
    await handleResponse(
      await fetch(`/api/sessions/${id}/start-planning`, {
        method: 'POST',
        headers: jsonHeaders,
        body: JSON.stringify({
          open_question_answers: openQuestionAnswers,
          extra_guidance: extraGuidance ?? null,
        }),
      })
    )
  },
  exportUrl(
    id: string,
    kind: 'analysis_report' | 'implementation_plan' | 'project_playbook',
    format: 'md' | 'json'
  ): string {
    return `/api/sessions/${id}/export/${kind}?format=${format}`
  },
  exportBundleUrl(id: string, format: 'md' | 'json'): string {
    return `/api/sessions/${id}/export/bundle?format=${format}`
  },
}

// Warm editorial palette aligned with DESIGN.md (zero cool blue/purple):
// Coral, Sage Teal, Warm Ochre, Terracotta Berry, Olive Moss, Warm Slate
const AGENT_COLORS = [
  {
    border: 'border-[#cc785c]/40',
    badge: 'bg-[#f7e9e3] text-[#8c432b] border-[#cc785c]/35',
    text: 'text-[#9e4c32]',
    dot: 'bg-[#cc785c]',
    accent: 'border-l-[#cc785c]',
    bar: 'bg-[#cc785c]',
  },
  {
    border: 'border-[#2d7a6c]/35',
    badge: 'bg-[#e5f1ee] text-[#1f5c51] border-[#2d7a6c]/30',
    text: 'text-[#216357]',
    dot: 'bg-[#2d7a6c]',
    accent: 'border-l-[#2d7a6c]',
    bar: 'bg-[#2d7a6c]',
  },
  {
    border: 'border-[#b87324]/35',
    badge: 'bg-[#f6ead9] text-[#7c4d14] border-[#b87324]/30',
    text: 'text-[#8c5718]',
    dot: 'bg-[#b87324]',
    accent: 'border-l-[#b87324]',
    bar: 'bg-[#b87324]',
  },
  {
    border: 'border-[#9e4a52]/35',
    badge: 'bg-[#f5e6e8] text-[#7a3139] border-[#9e4a52]/30',
    text: 'text-[#843840]',
    dot: 'bg-[#9e4a52]',
    accent: 'border-l-[#9e4a52]',
    bar: 'bg-[#9e4a52]',
  },
  {
    border: 'border-[#5a7247]/35',
    badge: 'bg-[#e9efe3] text-[#3f5330] border-[#5a7247]/30',
    text: 'text-[#475d37]',
    dot: 'bg-[#5a7247]',
    accent: 'border-l-[#5a7247]',
    bar: 'bg-[#5a7247]',
  },
  {
    border: 'border-[#6b655c]/35',
    badge: 'bg-[#eceae5] text-[#47423c] border-[#6b655c]/30',
    text: 'text-[#524d46]',
    dot: 'bg-[#6b655c]',
    accent: 'border-l-[#6b655c]',
    bar: 'bg-[#6b655c]',
  },
]

export function getAgentColor(codename: string, teamCodenames: string[]) {
  const idx = teamCodenames.findIndex((c) => c.toLowerCase() === codename.toLowerCase())
  return AGENT_COLORS[(idx >= 0 ? idx : 0) % AGENT_COLORS.length]
}

export function statusLabel(status: string): { label: string; color: string } {
  switch (status) {
    case 'idle':
      return { label: 'Hazır', color: 'bg-[#efe9de] text-[#3d3d3a] border border-[#e6dfd8]' }
    case 'running':
      return { label: 'Çalışıyor', color: 'bg-[#f7e9e3] text-[#9e4c32] border border-[#cc785c]/35' }
    case 'paused':
      return { label: 'Duraklatıldı', color: 'bg-[#f6ead9] text-[#8c5718] border border-[#d4a017]/40' }
    case 'stopped':
      return { label: 'Durduruldu', color: 'bg-[#efe9de] text-[#6c6a64] border border-[#d9cfc2]' }
    case 'synthesizing':
      return { label: 'Sentezleniyor', color: 'bg-[#e5f1ee] text-[#1f5c51] border border-[#2d7a6c]/30' }
    case 'awaiting_approval':
      return { label: 'Onay Bekliyor', color: 'bg-[#f6ead9] text-[#7c4d14] border border-[#e8a55a]/50' }
    case 'deadlock_review':
      return { label: 'Karar Bekliyor', color: 'bg-[#fae8e8] text-[#9c2f2f] border border-[#c64545]/35' }
    case 'completed':
      return { label: 'Tamamlandı', color: 'bg-[#e6f3e9] text-[#286336] border border-[#5db872]/40' }
    case 'failed':
      return { label: 'Hata', color: 'bg-[#fae8e8] text-[#9c2f2f] border border-[#c64545]/40' }
    default:
      return { label: status, color: 'bg-[#efe9de] text-[#3d3d3a]' }
  }
}
