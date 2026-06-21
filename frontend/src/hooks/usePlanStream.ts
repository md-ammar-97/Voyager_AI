import { useEffect, useRef, useState } from 'react'
import { createSSEConnection } from '../api/client'
import type {
  AgentName,
  AgentState,
  PlanState,
  SSEEvent,
  TransportSegment,
} from '../types/plan'

const AGENT_NAMES: AgentName[] = [
  'Orchestrator',
  'Destination Research',
  'Logistics',
  'Budget',
  'Review',
]

const SUCCESS_STATUSES = new Set(['complete', 'complete_with_gap', 'degraded'])

interface PlanStreamState {
  planState: PlanState | null
  agentStatuses: Record<string, AgentState>
  budgetTicks: Array<{ category: string; amount: number; running_total: number; currency: string }>
  logisticsStreams: TransportSegment[]
  events: SSEEvent[]
  isComplete: boolean
  isError: boolean
  errorMessage: string | null
  reviewPass: boolean | null
  reviewScore: number | null
  repairAttempt: number
}

export function usePlanStream(requestId: string | null) {
  const [state, setState] = useState<PlanStreamState>({
    planState: null,
    agentStatuses: Object.fromEntries(
      AGENT_NAMES.map((name) => [
        name,
        { name, status: 'idle', pct: 0, message: '' } as AgentState,
      ]),
    ),
    budgetTicks: [],
    logisticsStreams: [],
    events: [],
    isComplete: false,
    isError: false,
    errorMessage: null,
    reviewPass: null,
    reviewScore: null,
    repairAttempt: 0,
  })

  const esRef = useRef<EventSource | null>(null)
  const errorTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (!requestId) return

    const es = createSSEConnection(
      requestId,
      (event) => {
        // Cancel any pending error timer — a message arrived, so we're still connected
        if (errorTimerRef.current) {
          clearTimeout(errorTimerRef.current)
          errorTimerRef.current = null
        }
        setState((prev) => {
          const next = { ...prev, events: [...prev.events, event] }

          // Clear stale error state when a valid message arrives (SSE reconnected successfully)
          if (prev.isError && 'event' in event && event.event !== 'error') {
            next.isError = false
            next.errorMessage = null
          }

          if ('event' in event) {
            switch (event.event) {
              case 'state_snapshot': {
                const snap = (event as { event: string; data: PlanState & { agent_statuses?: Record<string, { status: string; pct: number; message: string }> } }).data
                next.planState = snap
                if (SUCCESS_STATUSES.has(snap.status)) {
                  next.isComplete = true
                  next.isError = false
                  next.errorMessage = null
                }
                if (snap.status === 'error' || snap.status === 'impossible_brief') {
                  next.isError = true
                  next.errorMessage = 'Connection lost'
                }
                // Hydrate agent statuses from snapshot — recovers events that fired before SSE connected
                if (snap.agent_statuses && Object.keys(snap.agent_statuses).length > 0) {
                  const hydrated: Record<string, AgentState> = { ...prev.agentStatuses }
                  for (const [name, s] of Object.entries(snap.agent_statuses)) {
                    hydrated[name] = {
                      name: name as AgentName,
                      status: s.status as AgentState['status'],
                      pct: s.pct,
                      message: s.message,
                    }
                  }
                  next.agentStatuses = hydrated
                }
                break
              }

              case 'agent_update': {
                const { agent, status, pct, message } = event as {
                  event: string; agent: string; status: string; pct: number; message: string
                }
                next.agentStatuses = {
                  ...prev.agentStatuses,
                  [agent]: { name: agent as AgentName, status: status as AgentState['status'], pct, message },
                }
                break
              }

              case 'budget_tick': {
                const { category, amount, running_total, currency } = event as {
                  event: string; category: string; amount: number; running_total: number; currency: string
                }
                next.budgetTicks = [...prev.budgetTicks, { category, amount, running_total, currency }]
                break
              }

              case 'logistics_stream': {
                const seg = event as unknown as TransportSegment & { event: string }
                next.logisticsStreams = [...prev.logisticsStreams, seg]
                break
              }

              case 'review_complete': {
                const rv = event as { event: string; pass: boolean; score: number; repair_needed: boolean; hard_failures?: string[] }
                next.reviewPass = rv.pass
                next.reviewScore = rv.score
                const hardCount = rv.hard_failures?.length ?? 0
                const reviewMsg = !rv.pass && hardCount > 0
                  ? `Hard checks failed: ${hardCount} issue${hardCount > 1 ? 's' : ''}`
                  : `Score: ${rv.score}`
                next.agentStatuses = {
                  ...next.agentStatuses,
                  Review: { name: 'Review', status: rv.pass ? 'complete' : 'error', pct: 100, message: reviewMsg },
                }
                break
              }

              case 'repair_start': {
                const r = event as { event: string; attempt: number }
                next.repairAttempt = r.attempt
                break
              }

              case 'review_start': {
                next.agentStatuses = {
                  ...next.agentStatuses,
                  Review: { name: 'Review', status: 'running', pct: 0, message: 'Reviewing plan...' },
                }
                break
              }

              case 'plan_complete':
                next.isComplete = true
                next.isError = false
                next.errorMessage = null
                break

              case 'error': {
                const err = event as { event: string; message: string }
                next.isError = true
                next.errorMessage = err.message
                break
              }
            }
          }

          return next
        })
      },
      () => {
        // Debounce: only show the error banner if the connection doesn't recover within 8s.
        // Normal SSE close-and-reconnect cycles (e.g. plan complete) fire onerror too —
        // we don't want to flash the banner for those.
        if (errorTimerRef.current) clearTimeout(errorTimerRef.current)
        errorTimerRef.current = setTimeout(() => {
          setState((prev) => ({ ...prev, isError: true, errorMessage: 'Connection lost' }))
        }, 8000)
      },
    )

    esRef.current = es

    return () => {
      es.close()
      esRef.current = null
      if (errorTimerRef.current) clearTimeout(errorTimerRef.current)
    }
  }, [requestId])

  return state
}
