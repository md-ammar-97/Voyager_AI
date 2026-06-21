import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import { TopNavBar } from '../ui/TopNavBar'
import { CrowdTag } from '../ui/CrowdTag'
import { ReviewVerdictBanner } from '../ui/ReviewVerdictBanner'
import { DeliveryBanner } from '../ui/DeliveryBanner'
import { MapView } from '../ui/MapView'
import { GroupPanel } from '../ui/GroupPanel'
import { InTripPanel } from '../ui/InTripPanel'
import { getStoredLocale } from '../../utils/locale'
import { upsertSavedPlan } from '../../utils/savedPlans'
import type { BudgetBreakdown, FlightSegment, Itinerary, ItineraryBlock, ItineraryDay, PlanState, VisaResult } from '../../types/plan'
import { StreamingScreen } from './StreamingScreen'

// ── Budget Breakdown Card ─────────────────────────────────────────────────────

function BudgetCard({ budget }: { budget: BudgetBreakdown }) {
  const categories = ['stay', 'transport', 'food', 'activities', 'buffer'] as const
  const total = budget.estimated_total || 1

  return (
    <div className="border border-outline p-6 hover:shadow-flat-lift transition-shadow">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
          Budget Breakdown
        </h3>
        <span className="text-body-sm text-on-surface-variant">{budget.currency}</span>
      </div>

      <div className="space-y-3">
        {categories.map((cat) => {
          const amount = budget[cat] as number
          const pct = Math.min(100, (amount / total) * 100)
          const isHigh = cat === 'stay' && pct > 50
          return (
            <div key={cat}>
              <div className="flex justify-between text-body-sm mb-1">
                <span className="capitalize text-on-surface">{cat}</span>
                <span className="text-on-surface-variant font-mono-ui">${amount.toFixed(0)}</span>
              </div>
              <div className="h-1 bg-outline">
                <div
                  className={`h-full transition-all ${isHigh ? 'bg-terracotta-alert' : 'bg-primary'}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          )
        })}

        <div className="pt-2 border-t border-outline flex justify-between text-body-sm font-semibold">
          <span>Estimated Total</span>
          <span>{budget.within_budget ? '✓' : '⚠'} ${total.toFixed(0)}</span>
        </div>
      </div>

      {!budget.within_budget && budget.alternatives.length > 0 && (
        <div className="mt-4 p-3 border border-terracotta-alert">
          <p className="text-label font-semibold uppercase text-terracotta-alert mb-1">Budget Alert</p>
          {budget.alternatives.slice(0, 2).map((alt, i) => (
            <p key={i} className="text-body-sm text-on-surface mt-1">
              Save ~${alt.estimated_saving.toFixed(0)}: {alt.suggestion}
            </p>
          ))}
        </div>
      )}
    </div>
  )
}

// ── Flight + Visa Panel ───────────────────────────────────────────────────────

const VISA_COLORS: Record<string, string> = {
  visa_free: 'text-sage-safe border-sage-safe',
  citizen: 'text-sage-safe border-sage-safe',
  esta: 'text-on-surface border-outline',
  eta: 'text-on-surface border-outline',
  e_visa: 'text-on-surface border-outline',
  visa_on_arrival: 'text-on-surface border-outline',
  visa_required: 'text-terracotta-alert border-terracotta-alert',
  schengen_visa: 'text-on-surface border-outline',
  b2_visa: 'text-terracotta-alert border-terracotta-alert',
  visitor_visa: 'text-on-surface border-outline',
  unknown: 'text-terracotta-alert border-terracotta-alert',
}

function FlightVisaPanel({ flight, visa }: { flight: FlightSegment | null; visa: VisaResult | null }) {
  if (!flight && !visa) return null

  return (
    <section className="mb-10 grid grid-cols-1 md:grid-cols-2 gap-4">
      {flight && (
        <div className="border border-outline p-5">
          <div className="flex items-center gap-2 mb-3">
            <span className="material-symbols-outlined text-on-surface-variant text-lg">flight_takeoff</span>
            <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
              Origin Flights
            </h3>
            {flight.is_estimate && (
              <span className="ml-auto text-label text-on-surface-variant border border-outline px-1.5 py-0.5">
                est.
              </span>
            )}
          </div>

          <div className="flex items-baseline gap-3 mb-2">
            <span className="font-mono-ui text-headline-sm text-primary">
              {flight.origin_iata} → {flight.destination_iata}
            </span>
          </div>

          <p className="text-body-sm text-on-surface-variant mb-3">
            {flight.origin_city} → {flight.destination_city}
            {flight.travel_month && ` · ${flight.travel_month}`}
          </p>

          <div className="flex items-baseline gap-4">
            {flight.est_price_usd !== null && (
              <div>
                <p className="text-label text-on-surface-variant uppercase tracking-widest">Est. Price</p>
                <p className="font-serif text-headline-sm text-primary">${flight.est_price_usd.toFixed(0)}</p>
              </div>
            )}
            {flight.typical_duration_min !== null && (
              <div>
                <p className="text-label text-on-surface-variant uppercase tracking-widest">Duration</p>
                <p className="text-body-md text-on-surface font-semibold">
                  {Math.floor(flight.typical_duration_min / 60)}h {flight.typical_duration_min % 60}m
                </p>
              </div>
            )}
          </div>

          {flight.notes && (
            <p className="text-label text-on-surface-variant mt-3 leading-relaxed">{flight.notes}</p>
          )}

          <p className="text-label text-on-surface-variant mt-2 opacity-60">
            Source: {flight.data_source}
          </p>
        </div>
      )}

      {visa && (
        <div className="border border-outline p-5">
          <div className="flex items-center gap-2 mb-3">
            <span className="material-symbols-outlined text-on-surface-variant text-lg">travel_explore</span>
            <h3 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
              Visa Requirements
            </h3>
          </div>

          <div className={`inline-block mb-3 px-2 py-1 border text-label font-semibold uppercase tracking-widest ${VISA_COLORS[visa.entry_type || 'unknown'] || 'text-on-surface border-outline'}`}>
            {visa.entry_type_display || visa.entry_type || 'Check Required'}
          </div>

          <div className="flex gap-6 mb-3">
            {visa.cost_usd !== null && (
              <div>
                <p className="text-label text-on-surface-variant uppercase tracking-widest">Cost</p>
                <p className="text-body-md font-semibold text-on-surface">
                  {visa.cost_usd === 0 ? 'Free' : `$${visa.cost_usd.toFixed(0)}`}
                </p>
              </div>
            )}
            {visa.processing_days !== null && visa.processing_days > 0 && (
              <div>
                <p className="text-label text-on-surface-variant uppercase tracking-widest">Processing</p>
                <p className="text-body-md font-semibold text-on-surface">{visa.processing_days} days</p>
              </div>
            )}
          </div>

          {visa.caveat && (
            <p className="text-body-sm text-on-surface-variant leading-relaxed mb-3">{visa.caveat}</p>
          )}

          {visa.official_embassy_url && (
            <a
              href={visa.official_embassy_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-label text-primary hover:underline"
            >
              <span className="material-symbols-outlined text-sm">open_in_new</span>
              Official source
            </a>
          )}

          <p className="text-label text-on-surface-variant mt-2 opacity-60">
            {visa.passport_nationality.toUpperCase()} passport · Source: {visa.data_source}
          </p>
        </div>
      )}
    </section>
  )
}


// ── Timeline Slot ─────────────────────────────────────────────────────────────

function TimelineSlot({
  block,
  isLast,
  requestId,
  city,
}: {
  block: ItineraryBlock
  isLast: boolean
  requestId: string
  city: string
}) {
  const [showRationale, setShowRationale] = useState(false)
  const [bookingPending, setBookingPending] = useState(false)

  const handleBookClick = async (e: React.MouseEvent) => {
    e.preventDefault()
    if (bookingPending || !block.booking_url) return
    setBookingPending(true)
    try {
      const { tracked_url } = await api.recordBookingClick({
        request_id: requestId,
        partner: '',
        item_name: block.title,
        item_type: block.type || '',
        city,
        booking_url: block.booking_url,
      })
      window.open(tracked_url || block.booking_url, '_blank', 'noopener,noreferrer')
    } catch {
      window.open(block.booking_url, '_blank', 'noopener,noreferrer')
    } finally {
      setBookingPending(false)
    }
  }

  return (
    <div className="flex items-start relative pl-6">
      {/* Connector */}
      <div className="absolute left-0 top-0 bottom-0 flex flex-col items-center">
        <div className={`w-2 h-2 rounded-full flex-shrink-0 mt-1 ${block.type === 'transit' ? 'bg-outline' : 'bg-primary'}`} />
        {!isLast && <div className="flex-1 w-px bg-outline mt-1" />}
      </div>

      <div className="pb-4 flex-1 min-w-0">
        <div className="flex items-start justify-between gap-2">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-0.5">
              <span className="text-label text-on-surface-variant uppercase tracking-widest">
                {block.slot}
              </span>
              {block.crowd_level && <CrowdTag level={block.crowd_level} />}
            </div>
            <h4 className="text-body-md font-semibold text-primary">{block.title}</h4>
            <p className="text-body-sm text-on-surface-variant mt-0.5">{block.description}</p>

            {block.est_cost !== null && block.est_cost !== undefined && (
              <p className="text-label text-on-surface-variant font-mono-ui mt-1">
                ~${block.est_cost.toFixed(0)} {block.is_estimate && '(est.)'}
              </p>
            )}
          </div>

          {block.rationale && (
            <button
              onClick={() => setShowRationale(!showRationale)}
              className="flex-shrink-0 text-on-surface-variant hover:text-primary"
              title="Why this?"
              aria-label="Show rationale"
            >
              <span className="material-symbols-outlined text-xl">psychology</span>
            </button>
          )}
        </div>

        {showRationale && block.rationale && (
          <div className="mt-2 p-3 bg-surface-container text-body-sm">
            <p className="font-semibold text-on-surface-variant mb-1">WHY THIS?</p>
            <p className="text-on-surface">{block.rationale}</p>
            {block.source && (
              <p className="text-label text-on-surface-variant mt-1">
                Source: {block.source}
                {block.confidence && ` — ${block.confidence} confidence`}
              </p>
            )}
          </div>
        )}

        {block.crowd_note && (
          <p className="text-label text-sage-safe mt-1">💡 {block.crowd_note}</p>
        )}

        {block.booking_url && (
          <button
            onClick={handleBookClick}
            disabled={bookingPending}
            className="inline-flex items-center gap-1.5 mt-2 px-3 py-1 border border-primary text-label font-semibold uppercase tracking-widest hover:bg-primary hover:text-white transition-colors disabled:opacity-60"
          >
            {bookingPending ? (
              <div className="w-3 h-3 border border-current border-t-transparent rounded-full animate-spin" />
            ) : (
              <span className="material-symbols-outlined text-sm">open_in_new</span>
            )}
            Book this
          </button>
        )}
      </div>
    </div>
  )
}

// ── Share Bar ─────────────────────────────────────────────────────────────────

function ShareBar({ requestId }: { requestId: string }) {
  const [copied, setCopied] = useState(false)
  const [shareLoading, setShareLoading] = useState(false)
  const [shareError, setShareError] = useState('')

  const handleShare = async () => {
    setShareLoading(true)
    setShareError('')
    try {
      const { share_url } = await api.createShareLink(requestId)
      await navigator.clipboard.writeText(share_url)
      setCopied(true)
      setTimeout(() => setCopied(false), 3000)
    } catch (err) {
      setShareError(err instanceof Error ? err.message : 'Could not generate share link')
      setTimeout(() => setShareError(''), 4000)
    } finally {
      setShareLoading(false)
    }
  }

  const handlePdf = () => {
    window.open(`/api/v1/plans/${requestId}/pdf`, '_blank', 'noopener')
  }

  return (
    <div className="flex items-center gap-2">
      <button
        onClick={handlePdf}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-outline text-label text-on-surface-variant uppercase tracking-widest hover:border-primary hover:text-primary transition-colors"
        title="Download PDF"
      >
        <span className="material-symbols-outlined text-sm">download</span>
        PDF
      </button>

      <button
        onClick={handleShare}
        disabled={shareLoading}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-outline text-label text-on-surface-variant uppercase tracking-widest hover:border-primary hover:text-primary transition-colors disabled:opacity-60"
        title="Copy share link"
      >
        {shareLoading ? (
          <div className="w-3.5 h-3.5 border border-current border-t-transparent rounded-full animate-spin" />
        ) : (
          <span className="material-symbols-outlined text-sm">{copied ? 'check' : 'share'}</span>
        )}
        {copied ? 'Copied!' : 'Share'}
      </button>
      {shareError && (
        <span className="text-xs text-terracotta-alert ml-1">{shareError}</span>
      )}
    </div>
  )
}


// ── Version Switcher ──────────────────────────────────────────────────────────

function VersionSwitcher({
  requestId,
  currentVersion,
}: {
  requestId: string
  currentVersion: number
}) {
  const navigate = useNavigate()
  const [versions, setVersions] = useState<Array<{ id: string; version: number }>>([])

  useEffect(() => {
    if (currentVersion <= 1) return
    api.getVersions(requestId).then(setVersions).catch(() => {})
  }, [requestId, currentVersion])

  const prev = versions.find((v) => v.version === currentVersion - 1)
  if (!prev) return null

  return (
    <button
      onClick={() => navigate(`/plan/${prev.id}`)}
      className="inline-flex items-center gap-1.5 text-label text-on-surface-variant hover:text-primary transition-colors"
      aria-label={`Go to version ${currentVersion - 1}`}
    >
      <span className="material-symbols-outlined text-base">arrow_back</span>
      Previous Version (v{currentVersion - 1})
    </button>
  )
}

// ── Day Card ──────────────────────────────────────────────────────────────────

const ASPECT_RATIOS = ['aspect-[4/3]', 'aspect-square', 'aspect-[3/4]']

function DayCard({ day, index, isUpdating = false, isCompleted = false, requestId }: { day: ItineraryDay; index: number; isUpdating?: boolean; isCompleted?: boolean; requestId: string }) {
  const aspectClass = ASPECT_RATIOS[index % ASPECT_RATIOS.length]

  const dominantCrowd =
    day.blocks.find((b) => b.crowd_level)?.crowd_level ?? null

  return (
    <div
      className={`break-inside-avoid bg-surface-white border overflow-hidden hover:shadow-flat-lift hover:-translate-y-1 transition-all duration-300 group ${isUpdating ? 'border-primary/40 animate-pulse' : isCompleted ? 'border-sage-safe/50 opacity-70' : 'border-primary/10'}`}
      data-day-city={day.city}
    >
      {/* Day photo */}
      <div className={`relative ${aspectClass} bg-surface-container overflow-hidden`}>
        {day.image_url && (
          <img
            src={day.image_url}
            alt={`${day.city} — ${day.theme}`}
            className="absolute inset-0 w-full h-full object-cover"
            loading="lazy"
          />
        )}
        {isUpdating && (
          <div className="absolute inset-0 bg-primary/5 flex items-center justify-center z-10">
            <span className="text-label text-primary/70 uppercase tracking-widest">Updating…</span>
          </div>
        )}
        {isCompleted && (
          <div className="absolute top-3 left-3 z-10 flex items-center gap-1 bg-sage-safe text-white px-1.5 py-0.5">
            <span className="material-symbols-outlined text-sm">check_circle</span>
            <span className="text-[10px] font-bold uppercase tracking-widest">Done</span>
          </div>
        )}
        <div className="absolute inset-0 bg-gradient-to-t from-surface-carbon-overlay/80 to-transparent" />
        <div className="absolute bottom-3 left-3 right-3">
          <p className="text-label text-white/70 uppercase tracking-widest">Day {day.day}</p>
          <h3 className="font-serif text-headline-sm text-white leading-tight">{day.theme}</h3>
        </div>
        {dominantCrowd && (
          <div className="absolute top-3 right-3">
            <CrowdTag level={dominantCrowd} />
          </div>
        )}
      </div>

      {/* Timeline slots */}
      <div className="p-4 pt-5">
        {day.blocks.map((block, i) => (
          <TimelineSlot
            key={`${block.slot}-${i}`}
            block={block}
            isLast={i === day.blocks.length - 1}
            requestId={requestId}
            city={day.city}
          />
        ))}

        {day.day_logistics_note && (
          <p className="text-label text-on-surface-variant mt-2 pl-6">
            ℹ {day.day_logistics_note}
          </p>
        )}

        <div className="mt-3 pt-3 border-t border-outline flex justify-between text-label">
          <span className="text-on-surface-variant">{day.city}</span>
          <span className="font-mono-ui text-on-surface-variant">
            ~${day.estimated_day_cost.toFixed(0)}
          </span>
        </div>
      </div>
    </div>
  )
}

// ── Floating Nudge Input ──────────────────────────────────────────────────────

function FloatingNudgeInput({
  requestId,
  onRefineStarted,
  onClose,
}: {
  requestId: string
  onRefineStarted: (newRequestId: string, affectedDays: number[]) => void
  onClose: () => void
}) {
  const navigate = useNavigate()
  const [nudge, setNudge] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleRefine = async () => {
    if (!nudge.trim() || loading) return
    setLoading(true)
    setError(null)
    try {
      const result = await api.refinePlan(requestId, nudge.trim())
      setNudge('')
      onRefineStarted(result.new_request_id, result.affected_days)
      navigate(`/plan/${result.new_request_id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to apply changes')
    }
    setLoading(false)
  }

  return (
    <div className="fixed bottom-6 right-6 md:bottom-12 md:right-12 max-w-sm w-full z-30 shadow-xl bg-surface-white border border-surface-carbon-overlay focus-within:ring-1 focus-within:ring-primary">
      <div className="flex items-center justify-between px-3 pt-1.5 pb-0">
        <span className="text-label text-on-surface-variant uppercase tracking-widest">Refine plan</span>
        <button
          onClick={onClose}
          className="p-0.5 text-on-surface-variant hover:text-primary transition-colors"
          aria-label="Close"
        >
          <span className="material-symbols-outlined text-base">close</span>
        </button>
      </div>
      {error && (
        <div className="px-3 py-1.5 bg-terracotta-alert/10 border-b border-terracotta-alert/30">
          <p className="text-label text-terracotta-alert">{error}</p>
        </div>
      )}
      <div className="flex items-center px-3 py-2 gap-2">
        <span className="material-symbols-outlined text-on-surface-variant text-lg">edit</span>
        <input
          className="flex-1 bg-transparent text-body-sm text-primary outline-none placeholder:text-on-surface-variant"
          placeholder={loading ? 'Applying your changes…' : 'Tweak your plan…'}
          value={nudge}
          onChange={(e) => setNudge(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleRefine()}
          disabled={loading}
          autoFocus
        />
        <button
          onClick={handleRefine}
          disabled={!nudge.trim() || loading}
          className="p-1.5 bg-primary text-white disabled:opacity-40"
        >
          {loading ? (
            <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
          ) : (
            <span className="material-symbols-outlined text-lg">send</span>
          )}
        </button>
      </div>
    </div>
  )
}

// ── Main ItineraryScreen ──────────────────────────────────────────────────────

export function ItineraryScreen() {
  const { requestId } = useParams<{ requestId: string }>()
  const [plan, setPlan] = useState<PlanState | null>(null)
  const userLocale = getStoredLocale()
  const [loading, setLoading] = useState(true)
  const [isGenerating, setIsGenerating] = useState(false)
  const [affectedDays, setAffectedDays] = useState<number[]>([])
  const [completedDays, setCompletedDays] = useState<number[]>([])
  const [showMap, setShowMap] = useState(false)
  const [showNudge, setShowNudge] = useState(false)
  const [translatedItinerary, setTranslatedItinerary] = useState<Itinerary | null>(null)
  const [isTranslating, setIsTranslating] = useState(false)

  useEffect(() => {
    if (!requestId) return

    const persistCompletedPlan = (data: PlanState) => {
      if (!data.final_itinerary) return
      const summary = data.final_itinerary.trip_summary
      upsertSavedPlan({
        id: requestId,
        destination: summary.destination,
        duration_days: summary.duration_days,
        cities: summary.cities,
        estimated_total: summary.estimated_total,
        currency: summary.budget_currency || 'USD',
        review_pass: data.review_verdict?.pass ?? false,
        version: data.version,
        saved_at: new Date().toISOString(),
      })
    }

    const fetchPlan = async () => {
      try {
        const data = await api.getPlan(requestId)
        setPlan(data)

        const inProgress = ['pending', 'parsing', 'confirmed', 'generating', 'reviewing', 'repairing'].includes(
          data.status,
        )
        setIsGenerating(inProgress)

        // Persist to local itinerary list when plan is complete
        if (!inProgress) {
          persistCompletedPlan(data)
        }
      } catch {
        // Plan not ready yet — show streaming screen
        setIsGenerating(true)
      } finally {
        setLoading(false)
      }
    }

    fetchPlan()
  }, [requestId])

  const handlePlanReady = (data: PlanState) => {
    if (!requestId) return
    setPlan(data)
    setIsGenerating(false)
    setLoading(false)
    if (data.final_itinerary) {
      const summary = data.final_itinerary.trip_summary
      upsertSavedPlan({
        id: requestId,
        destination: summary.destination,
        duration_days: summary.duration_days,
        cities: summary.cities,
        estimated_total: summary.estimated_total,
        currency: summary.budget_currency || 'USD',
        review_pass: data.review_verdict?.pass ?? false,
        version: data.version,
        saved_at: new Date().toISOString(),
      })
    }
  }

  if (!requestId) return null
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  if (isGenerating || !plan?.final_itinerary) {
    return <StreamingScreen requestId={requestId} onPlanReady={handlePlanReady} />
  }

  const { final_itinerary, review_verdict, budget_breakdown } = plan
  const displayItinerary = translatedItinerary ?? final_itinerary

  const handleTranslate = async () => {
    if (isTranslating) return
    setIsTranslating(true)
    try {
      const res = await fetch(`/api/v1/plans/${requestId}/translated?locale=${userLocale}`)
      if (!res.ok) throw new Error()
      const data = await res.json()
      setTranslatedItinerary(data.itinerary)
    } catch {
      // silently fall back to original
    } finally {
      setIsTranslating(false)
    }
  }

  return (
    <div className="min-h-screen bg-surface-white">
      <TopNavBar />

      <main className="pt-16 px-margin-mobile md:px-margin-desktop pb-24">
        {/* Trip Header */}
        <section className="py-12">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8 items-start">
            <div className="lg:col-span-2">
              {/* Version switcher + share */}
              <div className="flex items-center justify-between mb-3">
                {plan.version > 1 ? (
                  <VersionSwitcher requestId={requestId} currentVersion={plan.version} />
                ) : (
                  <span />
                )}
                <div className="flex items-center gap-2">
                  {userLocale !== 'en' && (
                    translatedItinerary ? (
                      <button
                        onClick={() => setTranslatedItinerary(null)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-surface-container text-on-surface-variant text-label font-semibold uppercase tracking-widest hover:text-primary transition-colors"
                      >
                        <span className="material-symbols-outlined text-sm">translate</span>
                        View original
                      </button>
                    ) : (
                      <button
                        onClick={handleTranslate}
                        disabled={isTranslating}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-primary text-white text-label font-semibold uppercase tracking-widest hover:bg-on-surface transition-colors disabled:opacity-60"
                      >
                        <span className="material-symbols-outlined text-sm">translate</span>
                        {isTranslating ? 'Translating…' : `View in ${userLocale.toUpperCase()} →`}
                      </button>
                    )
                  )}
                  <ShareBar requestId={requestId} />
                </div>
              </div>
              <h1 className="font-serif text-headline-lg text-primary leading-tight">
                {displayItinerary.trip_summary.destination}
              </h1>
              <p className="text-body-lg text-on-surface-variant mt-2">
                {displayItinerary.trip_summary.duration_days} days ·{' '}
                {displayItinerary.trip_summary.cities.join(' + ')}
              </p>
              <p className="font-serif text-headline-sm text-primary mt-1">
                ${displayItinerary.trip_summary.estimated_total.toFixed(0)}{' '}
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

              {displayItinerary.trip_summary.preference_match_summary && (
                <p className="text-body-sm text-on-surface-variant mt-3">
                  {displayItinerary.trip_summary.preference_match_summary}
                </p>
              )}
            </div>

            {/* Map panel with toggle */}
            <div className="relative aspect-[4/3] overflow-hidden">
              <MapView requestId={requestId} className="absolute inset-0 w-full h-full" />
              <div className="absolute top-2 right-2 z-10">
                <button
                  onClick={() => setShowMap(!showMap)}
                  className="bg-surface-white border border-outline text-label uppercase tracking-widest px-2 py-1 text-on-surface-variant hover:text-primary transition-colors flex items-center gap-1"
                >
                  <span className="material-symbols-outlined text-sm">
                    {showMap ? 'view_list' : 'map'}
                  </span>
                  {showMap ? 'List' : 'Map'}
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* Flights + Visa (Phase 2) */}
        <FlightVisaPanel flight={plan.origin_flights ?? null} visa={plan.visa_result ?? null} />

        {/* Budget */}
        {budget_breakdown && (
          <section className="mb-10">
            <BudgetCard budget={budget_breakdown} />
          </section>
        )}

        {/* Caveats */}
        {displayItinerary.trip_summary.caveats.length > 0 && (
          <section className="mb-8 p-4 bg-[#fff3cd] border-l-4 border-[#c84c32]">
            <p className="text-label font-semibold uppercase tracking-widest mb-2">Important Notes</p>
            <ul className="space-y-1">
              {displayItinerary.trip_summary.caveats.map((c, i) => (
                <li key={i} className="text-body-sm text-on-surface">• {c}</li>
              ))}
            </ul>
          </section>
        )}

        {/* Day Cards / Map toggle */}
        <section>
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
              Your Itinerary
            </h2>
            <div className="flex border border-outline">
              <button
                onClick={() => setShowMap(false)}
                className={`px-3 py-1.5 text-label uppercase tracking-widest transition-colors ${!showMap ? 'bg-primary text-white' : 'text-on-surface-variant hover:text-primary'}`}
                aria-pressed={!showMap}
              >
                <span className="material-symbols-outlined text-sm align-middle mr-1">view_list</span>
                List
              </button>
              <button
                onClick={() => setShowMap(true)}
                className={`px-3 py-1.5 text-label uppercase tracking-widest transition-colors ${showMap ? 'bg-primary text-white' : 'text-on-surface-variant hover:text-primary'}`}
                aria-pressed={showMap}
              >
                <span className="material-symbols-outlined text-sm align-middle mr-1">map</span>
                Map
              </button>
            </div>
          </div>

          {showMap ? (
            <MapView
              requestId={requestId}
              className="w-full aspect-[16/9] md:aspect-[2/1]"
            />
          ) : (
            <div className="columns-1 md:columns-2 gap-gutter space-y-gutter">
              {displayItinerary.days.map((day, i) => (
                <DayCard
                  key={day.day}
                  day={day}
                  index={i}
                  requestId={requestId}
                  isUpdating={affectedDays.length > 0 && affectedDays.includes(day.day)}
                  isCompleted={completedDays.includes(day.day)}
                />
              ))}
            </div>
          )}
        </section>

        {/* User visible caveats from Review */}
        {review_verdict?.user_visible_caveats && review_verdict.user_visible_caveats.length > 0 && (
          <section className="mt-10 p-4 border border-outline">
            <p className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-2">
              Review Notes
            </p>
            {review_verdict.user_visible_caveats.map((c, i) => (
              <p key={i} className="text-body-sm text-on-surface mt-1">• {c}</p>
            ))}
          </section>
        )}

        {/* In-Trip Mode */}
        <section className="mt-6">
          <InTripPanel
            requestId={requestId}
            totalDays={displayItinerary.days.length}
            onCompletedDaysChange={setCompletedDays}
          />
        </section>

        {/* Group Planning */}
        <section className="mt-6">
          <GroupPanel requestId={requestId} />
        </section>

        {/* Affiliate disclosure */}
        <footer className="mt-16 pt-6 border-t border-outline">
          <p className="text-label text-on-surface-variant leading-relaxed max-w-2xl">
            <span className="font-semibold">Affiliate disclosure:</span> Some "Book this" links are affiliate links.
            If you book through them, Voyager AI may earn a small commission at no extra cost to you.
            This never influences which places are recommended — all suggestions are generated purely based on your brief and travel preferences.
          </p>
          <p className="text-label text-on-surface-variant mt-2">
            All prices are AI-generated estimates and may differ from actual rates. Always verify before booking.
          </p>
        </footer>
      </main>

      {showNudge ? (
        <FloatingNudgeInput
          requestId={requestId}
          onRefineStarted={(_newId, days) => setAffectedDays(days)}
          onClose={() => setShowNudge(false)}
        />
      ) : (
        <button
          onClick={() => setShowNudge(true)}
          className="fixed bottom-24 right-6 md:bottom-28 md:right-12 z-30 flex items-center gap-2 px-4 py-2.5 bg-primary text-white shadow-xl hover:bg-on-surface transition-colors"
          title="Refine your plan"
        >
          <span className="material-symbols-outlined text-lg">edit</span>
          <span className="text-label font-semibold tracking-wide">Refine</span>
        </button>
      )}
      <DeliveryBanner requestId={requestId} />
    </div>
  )
}
