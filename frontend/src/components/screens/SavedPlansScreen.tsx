import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { loadSavedPlans, removeSavedPlan, type SavedPlan } from '../../utils/savedPlans'
import { TopNavBar } from '../ui/TopNavBar'

function PlanCard({ plan, onRemove }: { plan: SavedPlan; onRemove: (id: string) => void }) {
  const date = new Date(plan.saved_at)
  const dateStr = date.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })

  return (
    <div className="group relative border border-primary/10 bg-surface-white hover:shadow-flat-lift hover:-translate-y-0.5 transition-all duration-200">
      <button
        onClick={(event) => {
          event.preventDefault()
          onRemove(plan.id)
        }}
        className="absolute top-3 right-3 z-10 opacity-0 group-hover:opacity-100 transition-opacity text-on-surface-variant hover:text-terracotta-alert"
        title="Remove from list"
        aria-label="Remove plan"
      >
        <span className="material-symbols-outlined text-base">close</span>
      </button>

      <Link to={`/plan/${plan.id}`} className="block p-5">
        <div className="flex items-start justify-between gap-3 mb-3">
          <div className="flex-1 min-w-0">
            <h3 className="font-serif text-headline-sm text-primary leading-tight truncate">
              {plan.destination}
            </h3>
            <p className="text-body-sm text-on-surface-variant mt-0.5">
              {plan.duration_days} days - {plan.cities.slice(0, 3).join(' + ')}
              {plan.cities.length > 3 && ` +${plan.cities.length - 3}`}
            </p>
          </div>
          {plan.review_pass && (
            <span
              className="flex-shrink-0 material-symbols-outlined text-sage-safe text-base mt-0.5"
              title="Plan verified"
            >
              verified
            </span>
          )}
        </div>

        <div className="flex items-center justify-between">
          <p className="font-serif text-headline-sm text-primary">
            ${plan.estimated_total.toFixed(0)}{' '}
            <span className="text-body-sm text-on-surface-variant font-sans">
              {plan.currency}
            </span>
          </p>
          {plan.version > 1 && (
            <span className="text-label text-on-surface-variant border border-outline px-1.5 py-0.5">
              v{plan.version}
            </span>
          )}
        </div>

        <p className="text-label text-on-surface-variant mt-3 opacity-70">{dateStr}</p>
      </Link>
    </div>
  )
}

export function SavedPlansScreen() {
  const [plans, setPlans] = useState<SavedPlan[]>([])

  useEffect(() => {
    setPlans(loadSavedPlans())
  }, [])

  const handleRemove = (id: string) => {
    removeSavedPlan(id)
    setPlans((prev) => prev.filter((plan) => plan.id !== id))
  }

  return (
    <div className="min-h-screen bg-surface-white">
      <TopNavBar />

      <main className="pt-24 pb-24 px-margin-mobile md:px-margin-desktop">
        <div className="flex items-baseline justify-between mb-8">
          <div>
            <h1 className="font-serif text-headline-lg text-primary">My Itineraries</h1>
            <p className="text-body-md text-on-surface-variant mt-1">
              Plans you've created in this browser.
            </p>
          </div>
          <Link
            to="/"
            className="px-4 py-2 bg-primary text-white text-label font-semibold uppercase tracking-widest hover:opacity-90 transition"
          >
            + New Trip
          </Link>
        </div>

        {plans.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 text-center gap-4">
            <span className="material-symbols-outlined text-on-surface-variant text-5xl">
              flight_takeoff
            </span>
            <h2 className="font-serif text-headline-sm text-on-surface-variant">
              No itineraries yet
            </h2>
            <p className="text-body-md text-on-surface-variant max-w-sm">
              Plans you build will appear here so you can come back to them.
            </p>
            <Link
              to="/"
              className="mt-4 px-6 py-3 bg-primary text-white text-label font-semibold uppercase tracking-widest hover:opacity-90 transition"
            >
              Plan a trip -&gt;
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-gutter">
            {plans.map((plan) => (
              <PlanCard key={plan.id} plan={plan} onRemove={handleRemove} />
            ))}
          </div>
        )}
      </main>
    </div>
  )
}
