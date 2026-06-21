import type { Constraints, PlanState, SSEEvent } from '../types/plan'

const BASE = '/api/v1'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || `HTTP ${res.status}`)
  }
  return res.json()
}

export interface CreatePlanResponse {
  request_id: string
  status: string
  constraints?: Constraints
  feasibility?: string
  feasibility_note?: string
  counter_proposals?: Array<{ label: string; explanation: string; adjusted_constraints: object }>
  created_at: string
}

export const api = {
  createPlan: (user_brief: string, session_token?: string, locale?: string) =>
    request<CreatePlanResponse>('/plans', {
      method: 'POST',
      body: JSON.stringify({ user_brief, session_token, locale: locale || undefined }),
    }),

  getPlan: (request_id: string) =>
    request<PlanState>(`/plans/${request_id}`),

  updateConstraints: (request_id: string, updates: Partial<{
    cities: string[]
    duration_days: number
    budget_amount: number
    budget_currency: string
    preferences: string[]
    avoidances: string[]
  }>) =>
    request<{ request_id: string; constraints: Constraints }>(
      `/plans/${request_id}/constraints`,
      { method: 'PATCH', body: JSON.stringify(updates) },
    ),

  refinePlan: (request_id: string, nudge: string) =>
    request<{
      new_request_id: string
      original_request_id: string
      nudge: string
      nudge_summary: string
      affected_agents: string[]
      affected_days: number[]
      status: string
      version: number
    }>(
      `/plans/${request_id}/refine`,
      { method: 'PATCH', body: JSON.stringify({ nudge }) },
    ),

  getVersions: (request_id: string) =>
    request<Array<{ id: string; version: number; created_at: string; review_pass: boolean; final_status: string }>>(
      `/plans/${request_id}/versions`,
    ),

  createShareLink: (request_id: string) =>
    request<{ share_token: string; share_url: string; expires_at: string }>(
      `/plans/${request_id}/share`,
      { method: 'POST' },
    ),

  getSharedPlan: (token: string) =>
    request<{
      share_token: string
      read_only: boolean
      plan: import('../types/plan').PlanState
      summary: { destination: string; cities: string[]; duration_days: number; estimated_total: number; currency: string; review_pass: boolean; review_score: number }
    }>(`/plans/share/${token}`),

  recordBookingClick: (data: {
    request_id: string
    partner: string
    item_name: string
    item_type?: string
    city?: string
    booking_url?: string
  }) =>
    request<{ click_id: string; tracked_url: string; partner: string; recorded_at: string }>(
      '/events/booking-click',
      { method: 'POST', body: JSON.stringify(data) },
    ),
}

// SSE client hook helper
export function createSSEConnection(
  request_id: string,
  onEvent: (event: SSEEvent) => void,
  onError?: (err: Event) => void,
): EventSource {
  const es = new EventSource(`${BASE}/plans/${request_id}/stream`)

  es.onmessage = (e) => {
    try {
      const parsed = JSON.parse(e.data) as SSEEvent
      onEvent(parsed)
    } catch {
      // ignore parse errors
    }
  }

  if (onError) {
    es.onerror = onError
  }

  return es
}
