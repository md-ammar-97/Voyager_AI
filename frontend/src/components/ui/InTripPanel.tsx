/**
 * InTripPanel — in-trip companion controls.
 * Handles: trip activation, day completion, replan trigger, weather, flight status.
 */

import { useEffect, useState } from 'react'

const BASE = '/api/v1'

async function req<T>(path: string, options?: RequestInit): Promise<T> {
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

// ── Types ─────────────────────────────────────────────────────────────────────

interface MobileView {
  request_id: string
  destination: string
  trip_mode: string
  current_day: number
  today: {
    day_number: number
    date: string | null
    city: string
    theme: string
    blocks: Array<{ time: string | null; title: string; crowd_tag: string | null; est_cost_usd: number | null }>
  } | null
  completed_days: number[]
  days_remaining: number
}

interface DayWeather {
  date: string
  temp_max_c: number
  temp_min_c: number
  description: string
  wmo_code: number
  precip_prob_pct: number
}

interface WeatherForecast {
  city: string
  days: DayWeather[]
}

interface FlightStatus {
  flight_number: string
  origin_iata: string | null
  destination_iata: string | null
  scheduled_departure: string | null
  actual_departure: string | null
  scheduled_arrival: string | null
  actual_arrival: string | null
  status: string
  delay_min: number | null
  is_airborne: boolean | null
  data_source: string
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function weatherIcon(code: number): string {
  if (code === 0) return 'wb_sunny'
  if (code <= 3) return 'partly_cloudy_day'
  if (code <= 48) return 'foggy'
  if (code <= 67) return 'rainy'
  if (code <= 77) return 'ac_unit'
  if (code <= 82) return 'rainy'
  return 'thunderstorm'
}

function flightStatusColor(status: string): string {
  switch (status) {
    case 'En Route': return 'text-sage-safe'
    case 'Landed': return 'text-on-surface-variant'
    case 'Delayed': return 'text-terracotta-alert'
    case 'Cancelled': return 'text-terracotta-alert'
    default: return 'text-on-surface-variant'
  }
}

function formatISOTime(iso: string | null): string {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return iso
  }
}

const REPLAN_REASONS = [
  { value: 'weather', label: 'Weather disruption' },
  { value: 'missed_transport', label: 'Missed transport' },
  { value: 'budget_shortfall', label: 'Budget shortfall' },
  { value: 'attraction_closed', label: 'Attraction closed' },
  { value: 'health', label: 'Health / rest needed' },
  { value: 'other', label: 'Other' },
]

// ── Props ─────────────────────────────────────────────────────────────────────

export interface InTripPanelProps {
  requestId: string
  totalDays: number
  onCompletedDaysChange: (completedDays: number[]) => void
}

// ── Component ─────────────────────────────────────────────────────────────────

export function InTripPanel({ requestId, totalDays, onCompletedDaysChange }: InTripPanelProps) {
  const [mobile, setMobile] = useState<MobileView | null>(null)
  const [loading, setLoading] = useState(true)
  const [activating, setActivating] = useState(false)
  const [completingDay, setCompletingDay] = useState<number | null>(null)
  const [showReplan, setShowReplan] = useState(false)
  const [replanReason, setReplanReason] = useState('weather')
  const [replanNotes, setReplanNotes] = useState('')
  const [replanLoading, setReplanLoading] = useState(false)
  const [replanSuccess, setReplanSuccess] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Weather state
  const [weather, setWeather] = useState<WeatherForecast | null>(null)

  // Flight tracker state
  const [showFlightTracker, setShowFlightTracker] = useState(false)
  const [flightInput, setFlightInput] = useState('')
  const [flightLoading, setFlightLoading] = useState(false)
  const [flightStatus, setFlightStatus] = useState<FlightStatus | null>(null)
  const [flightError, setFlightError] = useState<string | null>(null)

  const fetchMobile = async () => {
    try {
      const data = await req<MobileView>(`/plans/${requestId}/mobile`)
      setMobile(data)
      onCompletedDaysChange(data.completed_days)
      return data
    } catch {
      // Plan might not have in_trip data yet — this is fine
    } finally {
      setLoading(false)
    }
    return null
  }

  useEffect(() => {
    fetchMobile()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestId])

  // Fetch weather whenever the current city changes
  useEffect(() => {
    const city = mobile?.today?.city || mobile?.destination
    if (!city || mobile?.trip_mode !== 'active') return
    req<WeatherForecast>(`/plans/${requestId}/weather?city=${encodeURIComponent(city)}&days=5`)
      .then(setWeather)
      .catch(() => { /* weather is optional */ })
  }, [requestId, mobile?.today?.city, mobile?.destination, mobile?.trip_mode])

  const handleActivate = async () => {
    setActivating(true)
    setError(null)
    try {
      await req(`/plans/${requestId}/activate`, { method: 'POST', body: JSON.stringify({}) })
      await fetchMobile()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to activate trip')
    } finally {
      setActivating(false)
    }
  }

  const handleCompleteDay = async (dayNum: number) => {
    setCompletingDay(dayNum)
    setError(null)
    try {
      await req(`/plans/${requestId}/days/${dayNum}/complete`, { method: 'POST', body: JSON.stringify({}) })
      await fetchMobile()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to mark day complete')
    } finally {
      setCompletingDay(null)
    }
  }

  const handleReplan = async () => {
    setReplanLoading(true)
    setError(null)
    try {
      await req(`/plans/${requestId}/replan`, {
        method: 'POST',
        body: JSON.stringify({ trigger_reason: replanReason, notes: replanNotes || undefined }),
      })
      setReplanSuccess(true)
      setShowReplan(false)
      setReplanNotes('')
      setTimeout(() => setReplanSuccess(false), 5000)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to queue replan')
    } finally {
      setReplanLoading(false)
    }
  }

  const handleTrackFlight = async () => {
    const flight = flightInput.trim().toUpperCase()
    if (!flight) return
    setFlightLoading(true)
    setFlightError(null)
    setFlightStatus(null)
    try {
      const status = await req<FlightStatus>(
        `/plans/${requestId}/flight-status?flight=${encodeURIComponent(flight)}`
      )
      setFlightStatus(status)
    } catch (e) {
      setFlightError(e instanceof Error ? e.message : 'Could not fetch flight status')
    } finally {
      setFlightLoading(false)
    }
  }

  if (loading) return null

  const isActive = mobile?.trip_mode === 'active'
  const completedDays = mobile?.completed_days ?? []
  const currentDay = mobile?.current_day ?? 1
  const todayWeather = weather?.days[0]

  return (
    <div className="border border-outline">
      {/* Header */}
      <div className="flex items-center gap-3 px-4 py-3">
        <span className={`w-2 h-2 rounded-full flex-shrink-0 ${isActive ? 'bg-sage-safe' : 'bg-outline'}`} />
        <span className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
          {isActive ? `In Trip · Day ${currentDay} of ${totalDays}` : 'In-Trip Mode'}
        </span>
        {isActive && (
          <span className="ml-auto text-label text-on-surface-variant">
            {completedDays.length}/{totalDays} days done
          </span>
        )}
      </div>

      <div className="border-t border-outline p-4 space-y-4">
        {error && <p className="text-label text-terracotta-alert">{error}</p>}

        {!isActive ? (
          <div>
            <p className="text-body-sm text-on-surface-variant mb-3">
              Activate in-trip mode to track your progress day-by-day and trigger replans if disruptions occur.
            </p>
            <button
              onClick={handleActivate}
              disabled={activating}
              className="inline-flex items-center gap-2 px-4 py-2 bg-primary text-white text-label font-semibold uppercase tracking-widest hover:opacity-90 transition disabled:opacity-50"
            >
              {activating ? (
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              ) : (
                <span className="material-symbols-outlined text-base">flight_land</span>
              )}
              Start Trip
            </button>
          </div>
        ) : (
          <>
            {/* Today's summary */}
            {mobile?.today && (
              <div className="p-3 bg-surface-container">
                <p className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-2">
                  Today — Day {mobile.today.day_number}
                  {mobile.today.city && (
                    <span className="ml-2 normal-case font-normal">· {mobile.today.city}</span>
                  )}
                </p>
                <p className="font-serif text-headline-sm text-primary mb-2">{mobile.today.theme}</p>

                {/* Weather row */}
                {todayWeather && (
                  <div className="flex items-center gap-2 mb-2 text-body-sm text-on-surface-variant">
                    <span className="material-symbols-outlined text-base">{weatherIcon(todayWeather.wmo_code)}</span>
                    <span>
                      {Math.round(todayWeather.temp_min_c)}–{Math.round(todayWeather.temp_max_c)}°C
                      {' · '}{todayWeather.description}
                      {todayWeather.precip_prob_pct > 20 && ` · ${todayWeather.precip_prob_pct}% rain`}
                    </span>
                  </div>
                )}

                {mobile.today.blocks.slice(0, 3).map((b, i) => (
                  <p key={i} className="text-body-sm text-on-surface-variant">
                    {b.title}
                    {b.est_cost_usd !== null && (
                      <span className="ml-1 font-mono-ui">~${b.est_cost_usd.toFixed(0)}</span>
                    )}
                  </p>
                ))}
              </div>
            )}

            {/* Day completion buttons */}
            <div>
              <p className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-2">
                Mark Day Complete
              </p>
              <div className="flex flex-wrap gap-2">
                {Array.from({ length: totalDays }, (_, i) => i + 1).map((n) => {
                  const isDone = completedDays.includes(n)
                  return (
                    <button
                      key={n}
                      onClick={() => !isDone && handleCompleteDay(n)}
                      disabled={isDone || completingDay === n}
                      className={`w-9 h-9 text-label font-semibold flex items-center justify-center border transition ${
                        isDone
                          ? 'bg-sage-safe border-sage-safe text-white'
                          : 'border-outline text-on-surface-variant hover:border-primary hover:text-primary disabled:opacity-50'
                      }`}
                      title={isDone ? `Day ${n} done` : `Mark day ${n} complete`}
                    >
                      {completingDay === n ? (
                        <div className="w-3 h-3 border border-current border-t-transparent rounded-full animate-spin" />
                      ) : isDone ? (
                        <span className="material-symbols-outlined text-sm">check</span>
                      ) : (
                        n
                      )}
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Replan trigger */}
            {!showReplan && !replanSuccess && (
              <button
                onClick={() => setShowReplan(true)}
                className="inline-flex items-center gap-1.5 text-label font-semibold text-terracotta-alert hover:underline"
              >
                <span className="material-symbols-outlined text-base">restart_alt</span>
                Something changed — replan remaining days
              </button>
            )}

            {replanSuccess && (
              <p className="text-label text-sage-safe flex items-center gap-1">
                <span className="material-symbols-outlined text-base">check_circle</span>
                Replan queued — updated itinerary coming shortly.
              </p>
            )}

            {showReplan && (
              <div className="border border-outline p-3 space-y-2">
                <p className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
                  What changed?
                </p>
                <select
                  value={replanReason}
                  onChange={(e) => setReplanReason(e.target.value)}
                  className="w-full border border-outline px-2 py-2 text-body-sm text-on-surface bg-transparent focus:outline-none"
                >
                  {REPLAN_REASONS.map((r) => (
                    <option key={r.value} value={r.value}>{r.label}</option>
                  ))}
                </select>
                <textarea
                  className="w-full border border-outline px-2 py-2 text-body-sm text-primary bg-transparent placeholder:text-on-surface-variant focus:outline-none resize-none"
                  rows={2}
                  placeholder="Optional details…"
                  value={replanNotes}
                  onChange={(e) => setReplanNotes(e.target.value)}
                />
                <div className="flex gap-2">
                  <button
                    onClick={handleReplan}
                    disabled={replanLoading}
                    className="px-4 py-1.5 bg-terracotta-alert text-white text-label font-semibold uppercase tracking-widest disabled:opacity-50 hover:opacity-90 transition"
                  >
                    {replanLoading ? 'Queuing…' : 'Replan Now'}
                  </button>
                  <button
                    onClick={() => setShowReplan(false)}
                    className="text-label text-on-surface-variant hover:text-primary"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            {/* Flight Tracker */}
            <div className="border-t border-outline pt-3">
              <button
                onClick={() => setShowFlightTracker(!showFlightTracker)}
                className="inline-flex items-center gap-1.5 text-label font-semibold text-on-surface-variant hover:text-primary transition"
              >
                <span className="material-symbols-outlined text-base">flight</span>
                Track a flight
                <span className="material-symbols-outlined text-sm ml-0.5">
                  {showFlightTracker ? 'expand_less' : 'expand_more'}
                </span>
              </button>

              {showFlightTracker && (
                <div className="mt-3 space-y-2">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Flight number — e.g. JL123"
                      value={flightInput}
                      onChange={(e) => setFlightInput(e.target.value.toUpperCase())}
                      onKeyDown={(e) => e.key === 'Enter' && handleTrackFlight()}
                      className="flex-1 border border-outline px-2 py-2 text-body-sm text-primary bg-transparent placeholder:text-on-surface-variant focus:outline-none"
                    />
                    <button
                      onClick={handleTrackFlight}
                      disabled={!flightInput.trim() || flightLoading}
                      className="px-4 py-2 bg-primary text-white text-label font-semibold uppercase tracking-widest hover:opacity-90 transition disabled:opacity-50"
                    >
                      {flightLoading ? (
                        <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      ) : 'Track'}
                    </button>
                  </div>

                  {flightError && (
                    <p className="text-label text-terracotta-alert">{flightError}</p>
                  )}

                  {flightStatus && (
                    <div className="p-3 bg-surface-container space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="text-label font-semibold text-primary">
                          {flightStatus.flight_number}
                          {flightStatus.origin_iata && flightStatus.destination_iata && (
                            <span className="ml-2 font-normal text-on-surface-variant">
                              {flightStatus.origin_iata} → {flightStatus.destination_iata}
                            </span>
                          )}
                        </span>
                        <span className={`text-label font-semibold ${flightStatusColor(flightStatus.status)}`}>
                          {flightStatus.status}
                        </span>
                      </div>

                      {(flightStatus.scheduled_departure || flightStatus.scheduled_arrival) && (
                        <div className="flex gap-4 text-body-sm text-on-surface-variant">
                          {flightStatus.scheduled_departure && (
                            <span>
                              Dep {formatISOTime(flightStatus.scheduled_departure)}
                              {flightStatus.actual_departure &&
                               flightStatus.actual_departure !== flightStatus.scheduled_departure && (
                                <span className="ml-1 text-terracotta-alert">
                                  → {formatISOTime(flightStatus.actual_departure)}
                                </span>
                              )}
                            </span>
                          )}
                          {flightStatus.scheduled_arrival && (
                            <span>
                              Arr {formatISOTime(flightStatus.scheduled_arrival)}
                              {flightStatus.actual_arrival && (
                                <span className="ml-1 text-sage-safe">
                                  ✓ {formatISOTime(flightStatus.actual_arrival)}
                                </span>
                              )}
                            </span>
                          )}
                        </div>
                      )}

                      {flightStatus.delay_min !== null && flightStatus.delay_min > 0 && (
                        <p className="text-body-sm text-terracotta-alert">
                          Delayed {flightStatus.delay_min} min
                        </p>
                      )}

                      <p className="text-label text-on-surface-variant opacity-50 pt-0.5">
                        via {flightStatus.data_source}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
