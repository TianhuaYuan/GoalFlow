export interface Target {
  id: number
  title: string
  description: string
  status: string
  is_active: boolean
  deadline: string | null
  acceptance_criteria: string | null
}

/* ---------- 目标进度与校准 ---------- */

export interface TargetProgress {
  done_tasks: number
  total_tasks: number
  stages_done: number
  total_stages: number
  avg_mastery: number | null
  days_left: number | null
}

export interface CalibrationRecommendation {
  field: string
  current: string | null
  suggested: string | null
  reason: string
}

export interface CalibrationResult {
  recommendations: CalibrationRecommendation[]
  progress: TargetProgress
}

export interface Task {
  id: number
  plan_id: number | null
  stage_id: number | null
  title: string
  description: string
  task_type: string
  scheduled_date: string | null
  status: string
  importance: number
}

export interface Stage {
  id: number
  title: string
  description: string
  order_index: number
  duration_days: number
  status: string
  tasks: Task[]
}

export interface Plan {
  id: number
  target_id: number
  title: string
  description: string
  status: string
  stages: Stage[]
}

export interface Provider {
  id: number
  name: string
  provider_type: string
  base_url: string
  model: string
  is_active: boolean
  masked_api_key?: string
}

export interface Profile {
  nickname: string
  background: string
  goal: string
  style_preference: string
  onboarding_done: boolean
}

export interface UsageSummary {
  total_tokens: number
  budget: number
  budget_used_percent: number
  alert: boolean
  by_feature: { feature: string; prompt_tokens: number; completion_tokens: number; total_tokens: number; calls: number; percentage: number }[]
  /** additive 明细（批次升级）：按 provider+model 分组，旧后端可能缺省 */
  by_model?: { provider: string; model: string; prompt_tokens: number; completion_tokens: number; total_tokens: number; calls: number; percentage: number }[]
}

export interface UsageRecord {
  id: number
  feature: string
  provider: string
  model: string
  prompt_tokens: number
  completion_tokens: number
  total_tokens: number
  created_at: string | null
}

/* ---------- Agent 编排（多 Agent） ---------- */

export type AgentRunStatus =
  | 'created'
  | 'running'
  | 'awaiting_approval'
  | 'recoverable'
  | 'done'
  | 'failed'
  | 'cancelled'

export interface AgentRun {
  id: number
  thread_id: string
  intent: string
  status: AgentRunStatus
  state_snapshot: Record<string, unknown> | null
  owner_id?: string | null
  lease_until?: string | null
  heartbeat_at?: string | null
  attempt?: number
  metrics?: AgentRunMetrics
  created_at: string | null
  updated_at: string | null
}

export interface LearningEvent {
  id: number
  event_id: string
  event_type: string
  aggregate_type: string
  aggregate_id: string
  subject: string
  payload: Record<string, unknown>
  caused_by: string
  created_at: string | null
}

export interface InterventionProposal {
  id: number
  event_id: string
  kind: string
  rationale: string
  status: 'draft' | 'approved' | 'rejected' | 'executed'
  requires_user_confirmation: boolean
  created_at: string | null
}

export interface AgentRunMetrics {
  event_count: number
  latency_ms: number
  prompt_tokens: number
  completion_tokens: number
  error_count: number
}

export interface AgentEvent {
  id: number
  type: string
  payload: Record<string, unknown>
  created_at: string | null
}

export interface AgentRunDetail extends AgentRun {
  events: AgentEvent[]
}

/** SSE 事件载荷（type 来自 event: 行或 data.type） */
export interface AgentSSEPayload {
  node?: string
  role?: string
  message?: string
  pct?: number | null
  content?: string
  delta?: string
  detail?: string
  plan_id?: number
  title?: string
  summary?: string
  approved?: boolean
  status?: AgentRunStatus
  run_id?: number
  thread_id?: string
  event_id?: string
  parent_event_id?: string
  event_seq?: number
  attempt?: number
  latency_ms?: number
  prompt_tokens?: number
  completion_tokens?: number
  evaluator?: string
  decision?: string
  reasons?: string[]
  worker_status?: string
  evaluation?: {
    evaluator?: string
    decision?: string
    score?: number
    reasons?: string[]
  }
}
