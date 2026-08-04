export interface Target {
  id: number
  title: string
  description: string
  status: string
  is_active: boolean
  deadline: string | null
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
  by_feature: { feature: string; total_tokens: number; calls: number; percentage: number }[]
}
