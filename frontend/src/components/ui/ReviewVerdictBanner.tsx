interface ReviewVerdictBannerProps {
  pass: boolean
  score: number
  inProgress?: boolean
  honestGap?: string | null
}

export function ReviewVerdictBanner({ pass, score, inProgress, honestGap }: ReviewVerdictBannerProps) {
  if (inProgress) {
    return (
      <div className="flex items-center gap-3 px-4 py-3 border border-terracotta-alert">
        <div className="w-4 h-4 border-2 border-terracotta-alert border-t-transparent rounded-full animate-spin" />
        <span className="text-body-sm font-medium text-terracotta-alert uppercase tracking-wide">
          Reviewing plan…
        </span>
      </div>
    )
  }

  if (honestGap) {
    return (
      <div className="px-4 py-3 border border-outline bg-surface-container">
        <p className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-1">
          Plan Ready (With Caveats)
        </p>
        <p className="text-body-sm text-on-surface">{honestGap}</p>
      </div>
    )
  }

  return (
    <div className={`flex items-center gap-3 px-4 py-3 border ${pass ? 'border-sage-safe' : 'border-terracotta-alert'}`}>
      <span className={`material-symbols-outlined ${pass ? 'text-sage-safe' : 'text-terracotta-alert'}`}>
        {pass ? 'verified' : 'warning'}
      </span>
      <div>
        <p className={`text-label font-semibold uppercase tracking-widest ${pass ? 'text-sage-safe' : 'text-terracotta-alert'}`}>
          {pass ? `Plan Verified ✓` : 'Review Issues Found'}
        </p>
        <p className="text-body-sm text-on-surface-variant">
          Quality score: {score.toFixed(0)}/100
        </p>
      </div>
    </div>
  )
}
