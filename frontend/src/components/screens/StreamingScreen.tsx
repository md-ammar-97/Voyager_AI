import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { usePlanStream } from '../../hooks/usePlanStream'
import { api } from '../../api/client'
import type { AgentState, PlanState } from '../../types/plan'

interface StreamingScreenProps {
  requestId: string
  onPlanReady?: (plan: PlanState) => void
}

const AGENT_ORDER = ['Orchestrator', 'Destination Research', 'Logistics', 'Budget', 'Review']
const SUCCESS_STATUSES = new Set(['complete', 'complete_with_gap', 'degraded'])

function AgentRow({ agent }: { agent: AgentState }) {
  const dot =
    agent.status === 'running'
      ? 'bg-primary animate-pulse'
      : agent.status === 'complete'
      ? 'bg-sage-safe'
      : agent.status === 'error' || agent.status === 'timeout'
      ? 'bg-terracotta-alert'
      : 'bg-outline'

  return (
    <div className="flex items-center gap-3 py-2">
      <div className={`w-2 h-2 rounded-full flex-shrink-0 ${dot}`} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between">
          <span className="text-body-sm font-medium text-primary">{agent.name}</span>
          {agent.status === 'running' && (
            <span className="text-label text-on-surface-variant">{agent.pct}%</span>
          )}
          {agent.status === 'complete' && (
            <span className="material-symbols-outlined text-sage-safe text-sm">check</span>
          )}
        </div>
        {agent.message && (
          <p className="text-label text-on-surface-variant truncate">{agent.message}</p>
        )}
        {agent.status === 'running' && (
          <div className="mt-1 h-0.5 bg-outline">
            <div
              className="h-full bg-primary transition-all duration-300"
              style={{ width: `${agent.pct}%` }}
            />
          </div>
        )}
      </div>
    </div>
  )
}

function DayCardSkeleton() {
  return (
    <div className="border border-primary/10 bg-surface-white animate-writing-pulse">
      <div className="h-32 bg-surface-container animate-shimmer" />
      <div className="p-4 space-y-2">
        <div className="h-3 bg-surface-container rounded w-16 animate-shimmer" />
        <div className="h-5 bg-surface-container rounded w-3/4 animate-shimmer" />
        <div className="space-y-1">
          {[0, 1, 2].map((i) => (
            <div key={i} className="flex items-start gap-2 pt-2">
              <div className="w-2 h-2 rounded-full bg-outline mt-1.5 flex-shrink-0" />
              <div className="flex-1 h-3 bg-surface-container rounded animate-shimmer" />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export function StreamingScreen({ requestId, onPlanReady }: StreamingScreenProps) {
  const navigate = useNavigate()
  const { agentStatuses, budgetTicks, logisticsStreams, isComplete, isError, errorMessage, repairAttempt, planState } =
    usePlanStream(requestId)
  const completedRef = useRef(false)

  useEffect(() => {
    const syncCompletedPlan = async () => {
      if (completedRef.current) return
      if (!isComplete && (!planState || !SUCCESS_STATUSES.has(planState.status))) return

      completedRef.current = true
      try {
        const state = await api.getPlan(requestId)
        onPlanReady?.(state)
      } finally {
        navigate(`/plan/${requestId}`, { replace: true })
      }
    }
    void syncCompletedPlan()
  }, [isComplete, navigate, onPlanReady, planState, requestId])

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  useEffect(() => {
    if (isComplete) return

    const pollForCompletion = async () => {
      try {
        const state = await api.getPlan(requestId)
        if (SUCCESS_STATUSES.has(state.status)) {
          completedRef.current = true
          if (pollRef.current) clearInterval(pollRef.current)
          onPlanReady?.(state)
          navigate(`/plan/${requestId}`, { replace: true })
        }
      } catch {
        // keep polling
      }
    }

    pollRef.current = setInterval(async () => {
      await pollForCompletion()
    }, 3000)
    void pollForCompletion()

    return () => { if (pollRef.current) clearInterval(pollRef.current) }
  }, [isComplete, onPlanReady, requestId, navigate])

  // Confirmed plan failure — show error UI instead of streaming screen
  const isTerminalError = planState?.status === 'error' || planState?.status === 'impossible_brief'
  if (isTerminalError) {
    return (
      <div className="min-h-screen bg-surface-white flex flex-col items-center justify-center p-8">
        <p className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-2">
          Plan Generation Failed
        </p>
        <h1 className="font-serif text-3xl tracking-tight text-primary mb-4">Something went wrong</h1>
        <p className="text-body-sm text-on-surface-variant mb-8 text-center max-w-sm">
          We weren&apos;t able to complete your travel plan. This is usually a temporary service issue — please try again.
        </p>
        <button
          onClick={() => navigate('/')}
          className="px-6 py-3 bg-primary text-on-primary text-body-sm font-medium hover:opacity-90 transition-opacity"
        >
          Start a new plan
        </button>
      </div>
    )
  }

  const latestBudget = budgetTicks[budgetTicks.length - 1]
  const budgetByCategory = budgetTicks.reduce<Record<string, number>>((acc, tick) => {
    acc[tick.category] = tick.amount
    return acc
  }, {})
  const totalSoFar = latestBudget?.running_total ?? 0

  return (
    <div className="min-h-screen bg-surface-white">
      {/* Minimal nav */}
      <header className="fixed top-0 left-0 right-0 z-40 flex items-center justify-between px-margin-desktop py-4 bg-surface-white border-b border-outline">
        <span className="font-serif text-xl tracking-tight text-primary">Voyager AI</span>
        <span className="text-body-sm text-on-surface-variant">
          {repairAttempt > 0 ? `Refining plan (attempt ${repairAttempt})…` : 'Crafting your itinerary…'}
        </span>
      </header>

      <main className="pt-20 grid grid-cols-1 lg:grid-cols-3 gap-0 min-h-screen">
        {/* Left — Agent Activity */}
        <aside className="border-r border-outline p-6 lg:p-8">
          <h2 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-4">
            Agent Activity
          </h2>
          <div className="divide-y divide-outline">
            {AGENT_ORDER.map((name) => (
              <AgentRow
                key={name}
                agent={agentStatuses[name] ?? { name, status: 'idle', pct: 0, message: '' }}
              />
            ))}
          </div>

          {repairAttempt > 0 && (
            <div className="mt-4 p-3 border border-terracotta-alert/30 bg-surface-container">
              <p className="text-label text-terracotta-alert">
                ⚠ Repair attempt {repairAttempt}/2 — refining the plan…
              </p>
            </div>
          )}

          {isError && (
            <div className="mt-4 p-3 border border-terracotta-alert/50 bg-surface-container">
              <p className="text-label text-terracotta-alert font-semibold flex items-center gap-2">
                <span className="inline-block w-2 h-2 rounded-full bg-terracotta-alert animate-pulse" />
                Temporarily disconnected — retrying…
              </p>
              <p className="text-label text-on-surface-variant mt-1">
                {errorMessage || 'Connection dropped — will resume automatically'}
              </p>
            </div>
          )}
        </aside>

        {/* Center — Skeleton day cards */}
        <section className="p-6 lg:p-8 overflow-y-auto">
          <h2 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-4">
            Building Your Itinerary
          </h2>
          <div className="columns-1 gap-gutter space-y-gutter">
            {Array.from({ length: 5 }, (_, i) => (
              <DayCardSkeleton key={i} />
            ))}
          </div>
        </section>

        {/* Right — Live data panels */}
        <aside className="border-l border-outline p-6 lg:p-8 space-y-8">
          {/* Live Budget Ticker */}
          {budgetTicks.length > 0 && (
            <div>
              <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-3">
                Live Budget
              </h3>
              <div className="space-y-2">
                {Object.entries(budgetByCategory).map(([cat, amount]) => (
                  <div key={cat}>
                    <div className="flex justify-between text-body-sm mb-0.5">
                      <span className="capitalize text-on-surface">{cat}</span>
                      <span className="text-on-surface-variant">${amount.toFixed(0)}</span>
                    </div>
                    <div className="h-1 bg-outline">
                      <div
                        className="h-full bg-primary transition-all duration-500"
                        style={{ width: totalSoFar > 0 ? `${Math.min(100, (amount / totalSoFar) * 100)}%` : '0%' }}
                      />
                    </div>
                  </div>
                ))}
                <div className="pt-1 border-t border-outline flex justify-between text-body-sm font-semibold">
                  <span>Total so far</span>
                  <span>${totalSoFar.toFixed(0)}</span>
                </div>
              </div>
            </div>
          )}

          {/* Logistics Stream */}
          {logisticsStreams.length > 0 && (
            <div>
              <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-3">
                Routes
              </h3>
              <div className="space-y-2">
                {logisticsStreams.map((seg, i) => (
                  <div key={i} className="flex items-center gap-2 text-body-sm">
                    <span className="text-on-surface font-medium">{seg.from}</span>
                    <span className="material-symbols-outlined text-on-surface-variant text-sm">arrow_forward</span>
                    <span className="text-on-surface font-medium">{seg.to}</span>
                    <span className="text-on-surface-variant ml-auto">{seg.duration_min}min</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </aside>
      </main>
    </div>
  )
}
