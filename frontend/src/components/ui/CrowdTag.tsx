import type { CrowdLevel } from '../../types/plan'

interface CrowdTagProps {
  level: CrowdLevel
  className?: string
}

const config: Record<CrowdLevel, { label: string; classes: string }> = {
  low: { label: 'Low Crowds', classes: 'bg-sage-safe text-white' },
  medium: { label: 'Moderate', classes: 'bg-surface-carbon-overlay/70 text-white' },
  high: { label: 'Peak Hours', classes: 'bg-terracotta-alert text-white' },
}

export function CrowdTag({ level, className = '' }: CrowdTagProps) {
  const { label, classes } = config[level]
  return (
    <span className={`inline-block px-2 py-0.5 text-label font-semibold uppercase tracking-widest ${classes} ${className}`}>
      {label}
    </span>
  )
}
