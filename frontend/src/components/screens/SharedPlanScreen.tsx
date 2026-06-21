/**
 * Read-only itinerary view served via share token.
 * No nudge input, no delivery banner, no auth required.
 */
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../../api/client'
import { TopNavBar } from '../ui/TopNavBar'
import { CrowdTag } from '../ui/CrowdTag'
import { ReviewVerdictBanner } from '../ui/ReviewVerdictBanner'
import type { BudgetBreakdown, ItineraryBlock, ItineraryDay, PlanState } from '../../types/plan'

// ── Compact block list ────────────────────────────────────────────────────────

function BlockRow({ block, isLast }: { block: ItineraryBlock; isLast: boolean }) {
  return (
    <div className="flex items-start relative pl-6">
      <div className="absolute left-0 top-0 bottom-0 flex flex-col items-center">
        <div className={`w-2 h-2 rounded-full flex-shrink-0 mt-1 ${block.type === 'transit' ? 'bg-outline' : 'bg-primary'}`} />
        {!isLast && <div className="flex-1 w-px bg-outline mt-1" />}
      </div>
      <div className="pb-4 flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-0.5">
          <span className="text-label text-on-surface-variant uppercase tracking-widest">{block.slot}</span>
          {block.crowd_level && <CrowdTag level={block.crowd_level} />}
        </div>
        <h4 className="text-body-md font-semibold text-primary">{block.title}</h4>
        <p className="text-body-sm text-on-surface-variant mt-0.5">{block.description}</p>
        {block.est_cost !== null && block.est_cost !== undefined && (
          <p className="text-label text-on-surface-variant font-mono-ui mt-1">
            ~${block.est_cost.toFixed(0)} {block.is_estimate && '(est.)'}
          </p>
        )}
        {block.crowd_note && (
          <p className="text-label text-sage-safe mt-1">💡 {block.crowd_note}</p>
        )}
      </div>
    </div>
  )
}

function SharedDayCard({ day, index }: { day: ItineraryDay; index: number }) {
  const aspects = ['aspect-[4/3]', 'aspect-square', 'aspect-[3/4]']
  return (
    <div className="break-inside-avoid bg-surface-white border border-primary/10 overflow-hidden hover:shadow-flat-lift hover:-translate-y-1 transition-all duration-300">
      <div className={`relative ${aspects[index % aspects.length]} bg-surface-container overflow-hidden`}>
        <div className="absolute inset-0 bg-gradient-to-t from-surface-carbon-overlay/80 to-transparent" />
        <div className="absolute bottom-3 left-3 right-3">
          <p className="text-label text-white/70 uppercase tracking-widest">Day {day.day}</p>
          <h3 className="font-serif text-headline-sm text-white leading-tight">{day.theme}</h3>
        </div>
      </div>
      <div className="p-4 pt-5">
        {day.blocks.map((b, i) => (
          <BlockRow key={`${b.slot}-${i}`} block={b} isLast={i === day.blocks.length - 1} />
        ))}
        <div className="mt-3 pt-3 border-t border-outline flex justify-between text-label">
          <span className="text-on-surface-variant">{day.city}</span>
          <span className="font-mono-ui text-on-surface-variant">~${day.estimated_day_cost.toFixed(0)}</span>
        </div>
      </div>
    </div>
  )
}

function BudgetSummary({ budget }: { budget: BudgetBreakdown }) {
  const categories = ['stay', 'transport', 'food', 'activities', 'buffer'] as const
  const total = budget.estimated_total || 1
  return (
    <div className="border border-outline p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">Budget Breakdown</h3>
        <span className="text-body-sm text-on-surface-variant">{budget.currency}</span>
      </div>
      <div className="space-y-3">
        {categories.map((cat) => {
          const amount = budget[cat] as number
          const pct = Math.min(100, (amount / total) * 100)
          return (
            <div key={cat}>
              <div className="flex justify-between text-body-sm mb-1">
                <span className="capitalize text-on-surface">{cat}</span>
                <span className="text-on-surface-variant font-mono-ui">${amount.toFixed(0)}</span>
              </div>
              <div className="h-1 bg-outline">
                <div className="h-full bg-primary transition-all" style={{ width: `${pct}%` }} />
              </div>
            </div>
          )
        })}
        <div className="pt-2 border-t border-outline flex justify-between text-body-sm font-semibold">
          <span>Estimated Total</span>
          <span>{budget.within_budget ? '✓' : '⚠'} ${total.toFixed(0)}</span>
        </div>
      </div>
    </div>
  )
}

// ── Main ──────────────────────────────────────────────────────────────────────

export function SharedPlanScreen() {
  const { token } = useParams<{ token: string }>()
  const [data, setData] = useState<{
    plan: PlanState
    summary: { destination: string; cities: string[]; duration_days: number; estimated_total: number; currency: string; review_pass: boolean; review_score: number }
  } | null>(null)
  const [status, setStatus] = useState<'loading' | 'not_found' | 'expired' | 'ready'>('loading')

  useEffect(() => {
    if (!token) return
    api.getSharedPlan(token)
      .then((res) => {
        setData(res)
        setStatus('ready')
      })
      .catch((err: Error) => {
        if (err.message?.includes('expired') || err.message?.includes('410')) {
          setStatus('expired')
        } else {
          setStatus('not_found')
        }
      })
  }, [token])

  if (status === 'loading') {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  if (status === 'not_found') {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 text-center px-4">
        <h1 className="font-serif text-headline-md text-primary">Plan not found</h1>
        <p className="text-body-md text-on-surface-variant">This share link doesn't exist or has already been removed.</p>
        <a href="/" className="mt-4 px-6 py-2 bg-primary text-white text-label font-semibold uppercase tracking-widest hover:opacity-90 transition">
          Plan your own trip →
        </a>
      </div>
    )
  }

  if (status === 'expired') {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 text-center px-4">
        <h1 className="font-serif text-headline-md text-primary">Link expired</h1>
        <p className="text-body-md text-on-surface-variant">This share link expired after 30 days.</p>
        <a href="/" className="mt-4 px-6 py-2 bg-primary text-white text-label font-semibold uppercase tracking-widest hover:opacity-90 transition">
          Plan your own trip →
        </a>
      </div>
    )
  }

  if (!data) return null
  const { plan, summary } = data
  const { final_itinerary, review_verdict, budget_breakdown } = plan

  return (
    <div className="min-h-screen bg-surface-white">
      <TopNavBar />

      {/* Read-only badge */}
      <div className="bg-surface-container border-b border-outline">
        <div className="px-margin-mobile md:px-margin-desktop py-2 flex items-center justify-between">
          <span className="text-label text-on-surface-variant uppercase tracking-widest">
            Shared itinerary — read only
          </span>
          <a
            href="/"
            className="text-label font-semibold text-primary uppercase tracking-widest hover:underline"
          >
            Plan your own trip →
          </a>
        </div>
      </div>

      <main className="pt-8 px-margin-mobile md:px-margin-desktop pb-24">
        {/* Trip header */}
        <section className="py-10">
          <h1 className="font-serif text-headline-lg text-primary leading-tight">
            {summary.destination}
          </h1>
          <p className="text-body-lg text-on-surface-variant mt-2">
            {summary.duration_days} days · {summary.cities.join(' + ')}
          </p>
          <p className="font-serif text-headline-sm text-primary mt-1">
            ${summary.estimated_total.toFixed(0)}{' '}
            <span className="text-body-md text-on-surface-variant">estimated total</span>
          </p>

          {review_verdict && (
            <div className="mt-4">
              <ReviewVerdictBanner
                pass={review_verdict.pass}
                score={review_verdict.score}
                honestGap={review_verdict.honest_gap}
              />
            </div>
          )}
        </section>

        {/* Budget */}
        {budget_breakdown && (
          <section className="mb-10">
            <BudgetSummary budget={budget_breakdown} />
          </section>
        )}

        {/* Caveats */}
        {final_itinerary?.trip_summary?.caveats && final_itinerary.trip_summary.caveats.length > 0 && (
          <section className="mb-8 p-4 bg-[#fff3cd] border-l-4 border-[#c84c32]">
            <p className="text-label font-semibold uppercase tracking-widest mb-2">Important Notes</p>
            <ul className="space-y-1">
              {final_itinerary.trip_summary.caveats.map((c: string, i: number) => (
                <li key={i} className="text-body-sm text-on-surface">• {c}</li>
              ))}
            </ul>
          </section>
        )}

        {/* Day cards */}
        {final_itinerary?.days && (
          <section>
            <h2 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-6">
              Itinerary
            </h2>
            <div className="columns-1 md:columns-2 gap-gutter space-y-gutter">
              {final_itinerary.days.map((day: ItineraryDay, i: number) => (
                <SharedDayCard key={day.day} day={day} index={i} />
              ))}
            </div>
          </section>
        )}

        {/* CTA */}
        <section className="mt-16 py-12 text-center border-t border-outline">
          <h2 className="font-serif text-headline-md text-primary mb-2">Love this plan?</h2>
          <p className="text-body-md text-on-surface-variant mb-6">
            Create your own personalised itinerary with Voyager AI.
          </p>
          <a
            href="/"
            className="inline-block px-8 py-3 bg-primary text-white font-semibold uppercase tracking-widest hover:opacity-90 transition"
          >
            Plan my trip →
          </a>
        </section>

        {/* Affiliate disclosure */}
        <footer className="mt-8 pt-6 border-t border-outline">
          <p className="text-label text-on-surface-variant leading-relaxed max-w-2xl">
            All prices are AI-generated estimates. The original plan creator may have used affiliate links to support Voyager AI.
          </p>
        </footer>
      </main>
    </div>
  )
}
