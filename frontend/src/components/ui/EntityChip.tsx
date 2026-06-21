import { useState } from 'react'

type ChipState = 'extracting' | 'locked' | 'editing'

interface EntityChipProps {
  label: string
  value: string
  state: ChipState
  onEdit?: (newValue: string) => void
}

export function EntityChip({ label, value, state, onEdit }: EntityChipProps) {
  const [editing, setEditing] = useState(false)
  const [editValue, setEditValue] = useState(value)

  const handleSubmit = () => {
    onEdit?.(editValue)
    setEditing(false)
  }

  return (
    <div
      className={`inline-flex flex-col gap-0.5 px-3 py-2 border transition-all cursor-pointer select-none
        ${state === 'extracting' ? 'border-primary animate-extracting' : ''}
        ${state === 'locked' ? 'border-primary/30 hover:bg-surface-container' : ''}
        ${state === 'editing' || editing ? 'border-primary ring-1 ring-primary' : ''}
      `}
      onClick={() => state === 'locked' && !editing && setEditing(true)}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === 'Enter' && !editing && setEditing(true)}
    >
      <span className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
        {label}
      </span>

      {editing ? (
        <input
          autoFocus
          className="text-body-sm text-primary bg-transparent outline-none min-w-[80px]"
          value={editValue}
          onChange={(e) => setEditValue(e.target.value)}
          onBlur={handleSubmit}
          onKeyDown={(e) => {
            if (e.key === 'Enter') handleSubmit()
            if (e.key === 'Escape') setEditing(false)
          }}
        />
      ) : (
        <span className={`text-body-sm font-medium ${state === 'extracting' ? 'text-on-surface-variant' : 'text-primary'}`}>
          {state === 'extracting' ? '...' : value}
        </span>
      )}
    </div>
  )
}

export function AddChip({ onClick }: { onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="inline-flex items-center gap-1 px-3 py-2 border border-dashed border-outline text-on-surface-variant hover:border-primary hover:text-primary transition-colors text-body-sm"
    >
      <span className="material-symbols-outlined text-base">add</span>
      Add Parameter
    </button>
  )
}
