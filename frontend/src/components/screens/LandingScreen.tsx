import { useCallback, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import { AddChip, EntityChip } from '../ui/EntityChip'
import { TopNavBar } from '../ui/TopNavBar'
import { getStoredLocale } from '../../utils/locale'
import { MCPSetupModal } from '../ui/MCPSetupModal'
import type { Constraints } from '../../types/plan'

type ParseState = 'idle' | 'parsing' | 'parsed' | 'error'

export function LandingScreen() {
  const navigate = useNavigate()
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const [brief, setBrief] = useState('')
  const [parseState, setParseState] = useState<ParseState>('idle')
  const [constraints, setConstraints] = useState<Constraints | null>(null)
  const [requestId, setRequestId] = useState<string | null>(null)
  const [feasibility, setFeasibility] = useState<string | null>(null)
  const [counterProposals, setCounterProposals] = useState<
    Array<{ label: string; explanation: string }>
  >([])
  const [error, setError] = useState<string | null>(null)
  const [showMCPModal, setShowMCPModal] = useState(false)

  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setBrief(e.target.value)
    e.target.style.height = 'auto'
    e.target.style.height = `${e.target.scrollHeight}px`
  }

  const handleSubmit = useCallback(async () => {
    if (!brief.trim() || parseState === 'parsing') return
    setParseState('parsing')
    setError(null)

    try {
      const locale = getStoredLocale()
      const res = await api.createPlan(brief.trim(), undefined, locale !== 'en' ? locale : undefined)
      setRequestId(res.request_id)
      setFeasibility(res.feasibility ?? null)

      if (res.status === 'impossible_brief') {
        setCounterProposals(res.counter_proposals ?? [])
        setParseState('parsed')
        return
      }

      if (res.constraints) {
        setConstraints(res.constraints as Constraints)
      }
      setParseState('parsed')
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to parse brief')
      setParseState('error')
    }
  }, [brief, parseState])

  const handleConfirm = () => {
    if (requestId) {
      navigate(`/plan/${requestId}`)
    }
  }

  const updateConstraint = async (field: string, value: unknown) => {
    if (!requestId || !constraints) return
    try {
      const res = await api.updateConstraints(requestId, { [field]: value } as Parameters<typeof api.updateConstraints>[1])
      setConstraints(res.constraints)
    } catch {
      // silent
    }
  }

  const scrollToPlan = () => {
    document.getElementById('plan')?.scrollIntoView({ behavior: 'smooth' })
    setTimeout(() => textareaRef.current?.focus(), 600)
  }

  return (
    <div className="bg-surface-white">
      <TopNavBar />

      {/* ── Section 1: Hero ───────────────────────────────────────────────── */}
      <section
        className="relative min-h-screen flex items-end pb-24"
        style={{ backgroundImage: 'url(/assets/hero.jpg)', backgroundSize: 'cover', backgroundPosition: 'center' }}
      >
        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/30 to-transparent" />
        <div className="relative z-10 px-margin-mobile md:px-margin-desktop max-w-4xl">
          <p className="text-white/70 text-label uppercase tracking-widest mb-3 font-medium">
            Voyager AI — Multi-Agent Travel Planner
          </p>
          <h1 className="font-serif text-5xl md:text-7xl text-white leading-none mb-6">
            Plan smarter.<br />Travel better.
          </h1>
          <p className="text-white/80 text-body-lg md:text-xl mb-10 max-w-xl">
            Describe your dream trip in plain language. Our AI agents research destinations, optimize budgets, and build a day-by-day itinerary — in under 60 seconds.
          </p>
          <div className="flex flex-wrap gap-4">
            <button
              onClick={scrollToPlan}
              className="px-8 py-4 bg-white text-primary font-semibold tracking-widest uppercase text-label hover:bg-surface-container transition-colors"
            >
              Plan My Trip →
            </button>
            <button
              onClick={scrollToPlan}
              className="px-8 py-4 border border-white/60 text-white font-semibold tracking-widest uppercase text-label hover:border-white transition-colors"
            >
              See How It Works ↓
            </button>
          </div>
        </div>
      </section>

      {/* ── Section 2: Connect — MCP + Telegram ──────────────────────────── */}
      <section id="mcp" className="py-24 px-margin-mobile md:px-margin-desktop bg-surface-container">
        <div className="max-w-5xl mx-auto">
          <p className="text-label uppercase tracking-widest text-on-surface-variant mb-2">Connect</p>
          <h2 className="font-serif text-headline-md text-primary mb-4">Use Voyager AI anywhere</h2>
          <p className="text-body-md text-on-surface-variant mb-12 max-w-xl">
            Voyager AI is not just a web app. Connect it to your AI assistant or chat with it on Telegram.
          </p>

          <div className="grid md:grid-cols-2 gap-6">
            {/* MCP Card */}
            <div className="bg-surface-white border border-outline p-8 flex flex-col">
              <div className="flex items-center gap-3 mb-4">
                <span className="material-symbols-outlined text-2xl text-primary">hub</span>
                <span className="font-semibold text-primary text-body-lg">MCP Server</span>
                <span className="ml-auto px-2 py-0.5 bg-primary text-white text-xs font-bold tracking-widest uppercase">
                  Claude
                </span>
              </div>
              <p className="text-body-sm text-on-surface-variant mb-6 flex-1">
                Connect Voyager AI as an MCP tool to <strong>Claude Desktop</strong>, <strong>Claude Code</strong>, or <strong>Cursor</strong>. Ask Claude to plan your next trip without leaving your AI assistant.
              </p>
              <div className="flex flex-wrap gap-2 mb-6 text-xs text-on-surface-variant">
                {['plan_trip', 'get_itinerary', 'refine_plan', 'request_delivery'].map((tool) => (
                  <code key={tool} className="bg-surface-container px-2 py-1 border border-outline font-mono">
                    {tool}
                  </code>
                ))}
              </div>
              <button
                onClick={() => setShowMCPModal(true)}
                className="w-full py-3 bg-primary text-white font-semibold tracking-widest uppercase text-label hover:bg-on-surface transition-colors"
              >
                Setup Guide →
              </button>
            </div>

            {/* Telegram Card */}
            <div className="bg-surface-white border border-outline p-8 flex flex-col">
              <div className="flex items-center gap-3 mb-4">
                <svg className="w-6 h-6 text-primary" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M12 0C5.373 0 0 5.373 0 12s5.373 12 12 12 12-5.373 12-12S18.627 0 12 0zm5.562 8.248-2.01 9.47c-.145.658-.537.818-1.084.508l-3-2.21-1.447 1.394c-.16.16-.295.295-.605.295l.213-3.053 5.56-5.023c.242-.213-.054-.333-.373-.12L6.26 14.4l-2.952-.924c-.642-.2-.654-.642.136-.953l11.527-4.443c.535-.194 1.003.13.591.168z"/>
                </svg>
                <span className="font-semibold text-primary text-body-lg">Telegram Bot</span>
                <span className="ml-auto px-2 py-0.5 bg-[#0088cc] text-white text-xs font-bold tracking-widest uppercase">
                  Bot
                </span>
              </div>
              <p className="text-body-sm text-on-surface-variant mb-6 flex-1">
                Chat with <strong>@voyagerai_mcp_bot</strong> on Telegram. Describe your trip, watch agents work in real time, and receive your itinerary + PDF directly in the chat — no browser needed.
              </p>
              <div className="flex flex-wrap gap-2 mb-6 text-xs text-on-surface-variant">
                {['Live agent progress', 'In-chat itinerary', 'PDF delivery', 'Refine by message'].map((f) => (
                  <span key={f} className="flex items-center gap-1 bg-surface-container px-2 py-1 border border-outline">
                    <span className="material-symbols-outlined text-xs text-sage-safe">check_circle</span>
                    {f}
                  </span>
                ))}
              </div>
              <a
                href="https://t.me/voyagerai_mcp_bot"
                target="_blank"
                rel="noopener noreferrer"
                className="w-full py-3 bg-[#0088cc] text-white font-semibold tracking-widest uppercase text-label hover:bg-[#0077b5] transition-colors text-center block"
              >
                Open @voyagerai_mcp_bot ↗
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* ── Section 3: How It Works ───────────────────────────────────────── */}
      <section id="how-it-works" className="py-24 px-margin-mobile md:px-margin-desktop">
        <div className="max-w-5xl mx-auto">
          <p className="text-label uppercase tracking-widest text-on-surface-variant mb-2">How it works</p>
          <h2 className="font-serif text-headline-md text-primary mb-12">From brief to itinerary in 60 seconds</h2>

          <div className="grid md:grid-cols-3 gap-10">
            {[
              {
                step: '01',
                icon: 'edit_note',
                title: 'Describe your trip',
                body: 'Write anything — a sentence, a paragraph, a wish list. Our orchestrator extracts cities, duration, budget, and preferences automatically.',
              },
              {
                step: '02',
                icon: 'psychology',
                title: 'Agents get to work',
                body: 'Destination Research, Logistics, Budget, and Review agents run in parallel — cross-checking prices, routes, and crowd levels in real time.',
              },
              {
                step: '03',
                icon: 'check_circle',
                title: 'Plan arrives, verified',
                body: 'Your day-by-day itinerary is reviewed for budget accuracy and feasibility before it reaches you. Request PDF delivery or refine with a nudge.',
              },
            ].map(({ step, icon, title, body }) => (
              <div key={step} className="flex flex-col">
                <div className="flex items-center gap-3 mb-4">
                  <span className="font-serif text-3xl text-outline">{step}</span>
                  <span className="material-symbols-outlined text-2xl text-primary">{icon}</span>
                </div>
                <h3 className="font-semibold text-primary mb-2">{title}</h3>
                <p className="text-body-sm text-on-surface-variant">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ── Section 4: Plan Your Trip (form) ─────────────────────────────── */}
      <section id="plan" className="py-24 px-margin-mobile md:px-margin-desktop bg-surface-container border-t border-outline">
        <div className="max-w-2xl mx-auto">
          <p className="text-label uppercase tracking-widest text-on-surface-variant mb-2">Start planning</p>
          <h2 className="font-serif text-headline-md text-primary mb-2">Where to?</h2>
          <p className="text-body-md text-on-surface-variant mb-10">
            Describe your trip in plain language. Be as specific or vague as you like.
          </p>

          {/* Trip brief input */}
          <div className="relative border-b-2 border-primary pb-2 mb-6">
            <textarea
              ref={textareaRef}
              value={brief}
              onChange={handleInput}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && brief.trim()) {
                  e.preventDefault()
                  handleSubmit()
                }
              }}
              placeholder="Plan a 5-day trip to Japan. Tokyo + Kyoto. $3,000 budget. Love food and temples, hate crowds."
              className="w-full resize-none bg-transparent font-serif text-headline-sm text-primary placeholder:text-outline outline-none min-h-[80px]"
              maxLength={5000}
              disabled={parseState === 'parsing' || parseState === 'parsed'}
            />
          </div>

          {/* Status */}
          {parseState === 'parsing' && (
            <div className="flex items-center gap-2 mb-4 text-body-sm text-on-surface-variant">
              <div className="w-3 h-3 border-2 border-primary border-t-transparent rounded-full animate-spin" />
              <span>Parsing your brief…</span>
            </div>
          )}
          {parseState === 'parsed' && (
            <div className="flex items-center gap-2 mb-4 text-body-sm text-sage-safe">
              <span className="material-symbols-outlined text-base">check_circle</span>
              <span>Constraints locked</span>
            </div>
          )}

          {/* Counter-proposals for infeasible briefs */}
          {feasibility === 'infeasible' && counterProposals.length > 0 && (
            <div className="mb-6 p-4 border border-terracotta-alert bg-surface-white">
              <p className="text-body-sm font-semibold text-terracotta-alert mb-3">
                We couldn't build this plan as described. Try one of these alternatives:
              </p>
              <div className="flex flex-col gap-2">
                {counterProposals.map((cp, i) => (
                  <button
                    key={i}
                    className="text-left px-3 py-2 border border-outline hover:border-primary text-body-sm transition-colors"
                    onClick={() => {
                      setBrief(cp.explanation)
                      setParseState('idle')
                      setFeasibility(null)
                      setCounterProposals([])
                    }}
                  >
                    <span className="font-semibold">{cp.label}</span>
                    <span className="text-on-surface-variant ml-2">{cp.explanation}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Constraint chips */}
          {constraints && parseState === 'parsed' && (
            <div className="flex flex-wrap gap-2 mb-8" role="group" aria-label="Parsed constraints">
              <EntityChip label="Destination" value={constraints.destination} state="locked" />
              <EntityChip
                label="Duration"
                value={`${constraints.duration_days} days`}
                state="locked"
                onEdit={(v) => {
                  const days = parseInt(v)
                  if (!isNaN(days)) updateConstraint('duration_days', days)
                }}
              />
              {constraints.budget && (
                <EntityChip
                  label="Budget"
                  value={`${constraints.budget.currency} ${constraints.budget.amount.toLocaleString()}`}
                  state="locked"
                  onEdit={(v) => {
                    const amount = parseFloat(v.replace(/[^0-9.]/g, ''))
                    if (!isNaN(amount)) updateConstraint('budget_amount', amount)
                  }}
                />
              )}
              {constraints.cities.map((city) => (
                <EntityChip key={city} label="City" value={city} state="locked" />
              ))}
              {constraints.preferences.slice(0, 3).map((pref) => (
                <EntityChip key={pref} label="Loves" value={pref} state="locked" />
              ))}
              {constraints.avoidances.slice(0, 2).map((av) => (
                <EntityChip key={av} label="Avoids" value={av} state="locked" />
              ))}
              <AddChip onClick={() => {}} />
            </div>
          )}

          {error && <p className="text-body-sm text-terracotta-alert mb-4">{error}</p>}

          <button
            onClick={parseState === 'idle' || parseState === 'error' ? handleSubmit : handleConfirm}
            disabled={parseState === 'parsing' || !brief.trim()}
            className="w-full py-4 bg-primary text-white font-semibold tracking-widest uppercase text-label
              disabled:opacity-40 disabled:cursor-not-allowed hover:bg-on-surface transition-colors"
          >
            {parseState === 'parsed' && feasibility !== 'infeasible'
              ? 'Confirm & Plan →'
              : parseState === 'parsing'
              ? 'Parsing…'
              : 'Plan My Trip →'}
          </button>
        </div>
      </section>

      {showMCPModal && <MCPSetupModal onClose={() => setShowMCPModal(false)} />}
    </div>
  )
}
