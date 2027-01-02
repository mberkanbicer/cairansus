export type ProviderKind =
  | 'claude'
  | 'codex'
  | 'agy'
  | 'custom_cli'
  | 'openai_api'
  | 'anthropic_api'
  | 'gemini_api'

export interface SavedApiKey {
  id: string
  label: string
  masked: string
  created_at: string
}

export interface DiscoveredCli {
  id: string
  name: string
  binary_path: string
  suggested_provider: ProviderKind
  suggested_codename: string
  suggested_args: string[]
  suggested_model: string | null
  read_only_verified?: boolean
  description: string
}

export interface AuditProfile {
  id: string
  label: string
  description: string
  task: string
}

export interface PrescanLead {
  kind: 'todo_fixme' | 'placeholder_mock' | 'not_implemented' | 'empty_error_handler' | string
  file_path: string
  line: number
  snippet: string
}

export interface PrescanSummary {
  total_files: number
  truncated: boolean
  languages: Record<string, number>
  summary_counts: Record<string, number>
  leads: PrescanLead[]
}

export interface GitDiffFile {
  status: string
  path: string
}

export interface GitDiffSummary {
  is_git_repo: boolean
  branch: string | null
  changed_files: GitDiffFile[]
  total_changed: number
}

export interface ComparedFinding {
  id: string
  title: string
  severity: string
  category: string
  file_path: string
}

export interface SessionComparison {
  has_previous: boolean
  previous_session: { id: string; title: string; created_at: string } | null
  comparison: {
    resolved: ComparedFinding[]
    persisting: ComparedFinding[]
    new: ComparedFinding[]
    counts: { resolved: number; persisting: number; new: number }
  } | null
  git_diff: GitDiffSummary
}

export interface ProviderQuota {
  provider: ProviderKind
  five_hour_remaining_pct: number | null
  five_hour_resets_at: string | null
  five_hour_delta: number | null
  weekly_remaining_pct: number | null
  weekly_resets_at: string | null
  weekly_delta: number | null
  source: string
  updated_at: string
}

export interface ProviderStatus {
  provider: ProviderKind
  label: string
  default_codename: string
  binary_path: string | null
  authenticated: boolean
  detail: string
  model_hints: string[]
  quota: ProviderQuota | null
}

export interface AgentPersona {
  codename: string
  provider: ProviderKind
  model: string | null
  effort: string | null
  enabled?: boolean
  cli_command?: string | null
  cli_args?: string[]
  api_base_url?: string | null
  api_key_env?: string | null
  api_key_id?: string | null
}

export interface UsageMetrics {
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  cache_creation_tokens: number
  thinking_tokens: number
  total_tokens: number
  context_window: number | null
  context_fill_pct: number | null
  num_turns: number
  compacted: boolean
  compaction_count: number
  cost_usd: number | null
}

export interface AgentTelemetry {
  codename: string
  total_tokens: number
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  thinking_tokens: number
  latest_context_fill_pct: number | null
  context_window: number | null
  compaction_count: number
  turns: number
}

export interface PhaseTelemetry {
  duration_seconds: number
  total_tokens: number
  input_tokens: number
  output_tokens: number
  thinking_tokens: number
  entry_count: number
}

export interface SessionTelemetry {
  agents: AgentTelemetry[]
  total_tokens: number
  total_compactions: number
  total_duration_seconds: number
  phases: Record<string, PhaseTelemetry>
}

export interface LiveProgressEvent {
  timestamp: string
  kind: string
  summary: string
  detail?: string | null
}

export interface LiveAgentState {
  codename: string
  phase: string
  round_number: number
  round_type: string
  attempt?: number | null
  max_attempts?: number | null
  status: 'running' | 'completed' | 'failed'
  started_at: string
  finished_at?: string | null
  duration_seconds?: number | null
  step_count: number
  last_summary: string
  last_kind?: string
  recent_events: LiveProgressEvent[]
}

export interface SessionSummary {
  id: string
  title: string
  target_dir: string
  task: string
  max_rounds: number
  phase: 'analysis' | 'planning' | 'playbook'
  status: string
  current_round: number
  team: AgentPersona[]
  allowed_extra_dirs?: string[]
  language?: string
  created_at: string
  updated_at: string
}

export interface BlackboardEntry {
  id: number
  session_id: string
  phase: 'analysis' | 'planning' | 'playbook'
  round_number: number
  round_type: string
  codename: string
  provider: ProviderKind
  model: string | null
  success: boolean
  payload: Record<string, any> | null
  error: string | null
  duration_seconds: number
  usage: UsageMetrics | null
  created_at: string
}

export interface UserNote {
  id: number
  session_id: string
  phase: 'analysis' | 'planning' | 'playbook'
  round_number: number
  content: string
  created_at: string
}

export interface ConsensusRow {
  id: string
  owner: string
  title: string
  meta: string
  stances: Record<string, string>
}

export interface ConsensusMatrix {
  phase: 'analysis' | 'planning' | 'playbook'
  codenames: string[]
  active_codenames?: string[]
  rows: ConsensusRow[]
  total_items: number
  agreed_items: number
}

export interface ArtifactRecord {
  id: number
  session_id: string
  kind: 'analysis_report' | 'implementation_plan' | 'project_playbook'
  payload: Record<string, any>
  markdown: string
  created_at: string
}

export interface SessionDetail {
  session: SessionSummary
  is_running: boolean
  is_paused: boolean
  entries: BlackboardEntry[]
  user_notes: UserNote[]
  consensus_matrix: {
    analysis: ConsensusMatrix
    planning: ConsensusMatrix
    playbook: ConsensusMatrix
  }
  telemetry: SessionTelemetry
  live_agents: LiveAgentState[]
  analysis_report: ArtifactRecord | null
  implementation_plan: ArtifactRecord | null
  project_playbook: ArtifactRecord | null
}
