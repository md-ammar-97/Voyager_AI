/**
 * GroupPanel — collaborative planning sidebar.
 * Handles: collaborator invite, cost-split view, proposal cards.
 * All API calls go to /api/v1/plans/{requestId}/...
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

interface Collaborator {
  id: string
  display_name: string
  role: string
  joined_at: string | null
  created_at: string
}

interface Proposal {
  id: string
  proposed_by_name: string
  field: string
  old_value: unknown
  new_value: unknown
  status: 'pending' | 'accepted' | 'rejected'
  created_at: string
}

interface CostSplit {
  total_estimated: number
  currency: string
  travelers: number
  per_person: number
  breakdown: Record<string, number>
}

// ── Invite Form ───────────────────────────────────────────────────────────────

function InviteForm({ requestId, onInvited }: { requestId: string; onInvited: () => void }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<'editor' | 'viewer'>('viewer')
  const [inviteUrl, setInviteUrl] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  const handleInvite = async () => {
    if (!name.trim() || loading) return
    setLoading(true)
    setError(null)
    try {
      const res = await req<{ invite_url: string }>(`/plans/${requestId}/collaborators`, {
        method: 'POST',
        body: JSON.stringify({ display_name: name.trim(), role, email: email.trim() || undefined }),
      })
      setInviteUrl(res.invite_url)
      setName('')
      setEmail('')
      onInvited()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Invite failed')
    } finally {
      setLoading(false)
    }
  }

  const copyLink = async () => {
    if (!inviteUrl) return
    await navigator.clipboard.writeText(inviteUrl)
    setCopied(true)
    setTimeout(() => setCopied(false), 2500)
  }

  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <input
          className="flex-1 border border-outline px-3 py-2 text-body-sm text-primary bg-transparent placeholder:text-on-surface-variant focus:outline-none focus:border-primary"
          placeholder="Collaborator name…"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleInvite()}
        />
        <select
          value={role}
          onChange={(e) => setRole(e.target.value as 'editor' | 'viewer')}
          className="border border-outline px-2 py-2 text-body-sm text-on-surface bg-transparent focus:outline-none"
        >
          <option value="viewer">Viewer</option>
          <option value="editor">Editor</option>
        </select>
      </div>
      <div className="flex gap-2">
        <input
          type="email"
          className="flex-1 border border-outline px-3 py-2 text-body-sm text-primary bg-transparent placeholder:text-on-surface-variant focus:outline-none focus:border-primary"
          placeholder="Email (optional — sends invite)"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleInvite()}
        />
        <button
          onClick={handleInvite}
          disabled={!name.trim() || loading}
          className="px-4 py-2 bg-primary text-white text-label font-semibold uppercase tracking-widest disabled:opacity-50 hover:opacity-90 transition"
        >
          {loading ? '…' : 'Invite'}
        </button>
      </div>

      {error && <p className="text-label text-terracotta-alert">{error}</p>}

      {inviteUrl && (
        <div className="flex items-center gap-2 p-2 bg-surface-container border border-outline">
          <p className="flex-1 text-label text-on-surface-variant truncate">{inviteUrl}</p>
          <button
            onClick={copyLink}
            className="flex-shrink-0 text-label font-semibold text-primary hover:underline"
          >
            {copied ? 'Copied!' : 'Copy'}
          </button>
        </div>
      )}
    </div>
  )
}

// ── Collaborator List ─────────────────────────────────────────────────────────

function CollaboratorList({
  requestId,
  collaborators,
  onRemoved,
}: {
  requestId: string
  collaborators: Collaborator[]
  onRemoved: () => void
}) {
  const handleRemove = async (id: string) => {
    try {
      await req(`/plans/${requestId}/collaborators/${id}`, { method: 'DELETE' })
      onRemoved()
    } catch {
      /* ignore */
    }
  }

  if (!collaborators.length) {
    return <p className="text-label text-on-surface-variant">No collaborators yet.</p>
  }

  return (
    <ul className="space-y-2">
      {collaborators.map((c) => (
        <li key={c.id} className="flex items-center justify-between py-1">
          <div>
            <span className="text-body-sm text-on-surface font-medium">{c.display_name}</span>
            <span className="ml-2 text-label text-on-surface-variant uppercase tracking-widest">{c.role}</span>
          </div>
          <button
            onClick={() => handleRemove(c.id)}
            className="text-label text-terracotta-alert hover:underline"
          >
            Remove
          </button>
        </li>
      ))}
    </ul>
  )
}

// ── Cost Split ────────────────────────────────────────────────────────────────

function CostSplitView({ requestId }: { requestId: string }) {
  const [split, setSplit] = useState<CostSplit | null>(null)
  const [loading, setLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const res = await req<CostSplit>(`/plans/${requestId}/cost-split`, { method: 'POST' })
      setSplit(res)
    } catch {
      /* plan not ready or no travelers info */
    } finally {
      setLoading(false)
    }
  }

  if (!split) {
    return (
      <button
        onClick={load}
        disabled={loading}
        className="text-label font-semibold text-primary hover:underline disabled:opacity-50"
      >
        {loading ? 'Calculating…' : 'Calculate cost split →'}
      </button>
    )
  }

  return (
    <div>
      <div className="flex items-baseline gap-4 mb-3">
        <div>
          <p className="text-label text-on-surface-variant uppercase tracking-widest">Per Person</p>
          <p className="font-serif text-headline-sm text-primary">
            {split.currency} {split.per_person.toFixed(0)}
          </p>
        </div>
        <div>
          <p className="text-label text-on-surface-variant uppercase tracking-widest">Travelers</p>
          <p className="text-body-md font-semibold text-on-surface">{split.travelers}</p>
        </div>
        <div>
          <p className="text-label text-on-surface-variant uppercase tracking-widest">Total</p>
          <p className="text-body-md font-semibold text-on-surface">{split.currency} {split.total_estimated.toFixed(0)}</p>
        </div>
      </div>

      <div className="space-y-1">
        {Object.entries(split.breakdown).map(([cat, amt]) => (
          <div key={cat} className="flex justify-between text-body-sm">
            <span className="capitalize text-on-surface-variant">{cat}</span>
            <span className="font-mono-ui text-on-surface">{split.currency} {amt.toFixed(0)}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ── Proposal Cards ────────────────────────────────────────────────────────────

function ProposalCard({
  requestId,
  proposal,
  onUpdated,
}: {
  requestId: string
  proposal: Proposal
  onUpdated: () => void
}) {
  const [loading, setLoading] = useState(false)

  const review = async (action: 'accept' | 'reject') => {
    setLoading(true)
    try {
      await req(`/plans/${requestId}/proposals/${proposal.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ action }),
      })
      onUpdated()
    } catch {
      /* ignore */
    } finally {
      setLoading(false)
    }
  }

  const statusColor =
    proposal.status === 'accepted'
      ? 'text-sage-safe'
      : proposal.status === 'rejected'
      ? 'text-terracotta-alert'
      : 'text-on-surface-variant'

  return (
    <div className="border border-outline p-3">
      <div className="flex items-start justify-between gap-2 mb-1">
        <p className="text-body-sm font-medium text-on-surface">
          <span className="text-on-surface-variant">{proposal.proposed_by_name}</span> proposes:
          change <strong>{proposal.field}</strong> to{' '}
          <code className="text-body-sm bg-surface-container px-1">
            {JSON.stringify(proposal.new_value)}
          </code>
        </p>
        <span className={`text-label uppercase tracking-widest flex-shrink-0 ${statusColor}`}>
          {proposal.status}
        </span>
      </div>

      {proposal.status === 'pending' && (
        <div className="flex gap-2 mt-2">
          <button
            onClick={() => review('accept')}
            disabled={loading}
            className="px-3 py-1 bg-sage-safe text-white text-label font-semibold uppercase tracking-widest disabled:opacity-50 hover:opacity-90 transition"
          >
            Accept
          </button>
          <button
            onClick={() => review('reject')}
            disabled={loading}
            className="px-3 py-1 border border-terracotta-alert text-terracotta-alert text-label font-semibold uppercase tracking-widest disabled:opacity-50 hover:bg-terracotta-alert hover:text-white transition"
          >
            Reject
          </button>
        </div>
      )}
    </div>
  )
}

// ── CreateProposalForm ────────────────────────────────────────────────────────

const PROPOSAL_FIELDS = [
  { value: 'cities', label: 'Cities' },
  { value: 'budget_amount', label: 'Budget Amount' },
  { value: 'duration_days', label: 'Duration (days)' },
  { value: 'preferences', label: 'Preferences' },
  { value: 'avoidances', label: 'Avoidances' },
] as const

type ProposalField = (typeof PROPOSAL_FIELDS)[number]['value']

function CreateProposalForm({ requestId, onCreated }: { requestId: string; onCreated: () => void }) {
  const [open, setOpen] = useState(false)
  const [field, setField] = useState<ProposalField>('cities')
  const [newValue, setNewValue] = useState('')
  const [name, setName] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async () => {
    if (!name.trim() || !newValue.trim() || loading) return
    setLoading(true)
    setError(null)
    let parsedValue: unknown = newValue.trim()
    try {
      parsedValue = JSON.parse(newValue)
    } catch {
      // leave as string
    }
    try {
      await req(`/plans/${requestId}/proposals`, {
        method: 'POST',
        body: JSON.stringify({ field, new_value: parsedValue, proposed_by_name: name.trim() }),
      })
      setOpen(false)
      setNewValue('')
      setName('')
      onCreated()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create proposal')
    } finally {
      setLoading(false)
    }
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="text-label font-semibold text-primary hover:underline">
        + Propose a change
      </button>
    )
  }

  return (
    <div className="border border-outline p-3 space-y-2">
      <div className="flex gap-2">
        <select
          value={field}
          onChange={(e) => setField(e.target.value as ProposalField)}
          className="flex-1 border border-outline px-2 py-1.5 text-body-sm text-on-surface bg-transparent focus:outline-none"
        >
          {PROPOSAL_FIELDS.map((f) => (
            <option key={f.value} value={f.value}>{f.label}</option>
          ))}
        </select>
        <input
          className="flex-1 border border-outline px-2 py-1.5 text-body-sm text-primary bg-transparent placeholder:text-on-surface-variant focus:outline-none"
          placeholder='New value (e.g. ["Kyoto","Osaka"] or 1500)'
          value={newValue}
          onChange={(e) => setNewValue(e.target.value)}
        />
      </div>
      <input
        className="w-full border border-outline px-2 py-1.5 text-body-sm text-primary bg-transparent placeholder:text-on-surface-variant focus:outline-none"
        placeholder="Your name"
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      {error && <p className="text-label text-terracotta-alert">{error}</p>}
      <div className="flex gap-2">
        <button
          onClick={submit}
          disabled={!name.trim() || !newValue.trim() || loading}
          className="px-3 py-1 bg-primary text-white text-label font-semibold uppercase tracking-widest disabled:opacity-50"
        >
          {loading ? '…' : 'Submit'}
        </button>
        <button onClick={() => setOpen(false)} className="text-label text-on-surface-variant hover:text-primary">
          Cancel
        </button>
      </div>
    </div>
  )
}

// ── Main GroupPanel ───────────────────────────────────────────────────────────

interface GroupPanelProps {
  requestId: string
}

export function GroupPanel({ requestId }: GroupPanelProps) {
  const [open, setOpen] = useState(false)
  const [collaborators, setCollaborators] = useState<Collaborator[]>([])
  const [proposals, setProposals] = useState<Proposal[]>([])
  const [tick, setTick] = useState(0)
  const refresh = () => setTick((t) => t + 1)

  useEffect(() => {
    if (!open) return
    req<Collaborator[]>(`/plans/${requestId}/collaborators`).then(setCollaborators).catch(() => {})
    req<Proposal[]>(`/plans/${requestId}/proposals`).then(setProposals).catch(() => {})
  }, [requestId, open, tick])

  const pendingCount = proposals.filter((p) => p.status === 'pending').length

  return (
    <div className="border border-outline">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-4 py-3 text-left"
        aria-expanded={open}
      >
        <div className="flex items-center gap-2">
          <span className="material-symbols-outlined text-on-surface-variant text-lg">group</span>
          <span className="text-label font-semibold uppercase tracking-widest text-on-surface-variant">
            Group Planning
          </span>
          {pendingCount > 0 && (
            <span className="px-1.5 py-0.5 bg-primary text-white text-[10px] font-bold rounded-full leading-none">
              {pendingCount}
            </span>
          )}
        </div>
        <span className="material-symbols-outlined text-on-surface-variant text-lg">
          {open ? 'expand_less' : 'expand_more'}
        </span>
      </button>

      {open && (
        <div className="border-t border-outline p-4 space-y-6">
          {/* Invite collaborators */}
          <div>
            <h4 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-3">
              Collaborators
            </h4>
            <InviteForm requestId={requestId} onInvited={refresh} />
            <div className="mt-3">
              <CollaboratorList requestId={requestId} collaborators={collaborators} onRemoved={refresh} />
            </div>
          </div>

          {/* Cost split */}
          <div>
            <h4 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-3">
              Cost Split
            </h4>
            <CostSplitView requestId={requestId} />
          </div>

          {/* Proposals */}
          <div>
            <h4 className="text-label font-semibold uppercase tracking-widest text-on-surface-variant mb-3">
              Proposals
            </h4>
            <div className="space-y-2 mb-3">
              {proposals.length === 0 && (
                <p className="text-label text-on-surface-variant">No proposals yet.</p>
              )}
              {proposals.map((p) => (
                <ProposalCard key={p.id} requestId={requestId} proposal={p} onUpdated={refresh} />
              ))}
            </div>
            <CreateProposalForm requestId={requestId} onCreated={refresh} />
          </div>
        </div>
      )}
    </div>
  )
}
