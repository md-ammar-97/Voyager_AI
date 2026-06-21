import { useState } from 'react'

type BannerState = 'default' | 'email-input' | 'telegram-instruction' | 'confirmed' | 'dismissed'

interface DeliveryBannerProps {
  requestId: string
}

export function DeliveryBanner({ requestId }: DeliveryBannerProps) {
  const [state, setState] = useState<BannerState>('default')
  const [emailValue, setEmailValue] = useState('')
  const [emailError, setEmailError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  if (state === 'dismissed') return null

  const submit = async (opts: { email?: string; telegramChatId?: string }) => {
    setIsSubmitting(true)
    try {
      const res = await fetch(`/api/v1/plans/${requestId}/delivery`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: opts.email || null,
          telegram_chat_id: opts.telegramChatId || null,
        }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || 'Request failed')
      }
      setState('confirmed')
    } catch (err) {
      setEmailError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setIsSubmitting(false)
    }
  }

  const validateEmail = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)

  const handleEmailSubmit = async () => {
    if (!validateEmail(emailValue)) {
      setEmailError('Enter a valid email address (e.g. you@example.com)')
      return
    }
    setEmailError('')
    await submit({ email: emailValue })
  }

  if (state === 'confirmed') {
    return (
      <div className="fixed bottom-0 left-0 right-0 z-50 border-t border-stone-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <span className="text-sm font-medium text-sage-safe">
            ✓ Delivery queued — check your inbox shortly
          </span>
          <button
            onClick={() => setState('dismissed')}
            className="text-xs text-stone-400 hover:text-stone-600"
          >
            Dismiss
          </button>
        </div>
      </div>
    )
  }

  if (state === 'email-input') {
    return (
      <div className="fixed bottom-0 left-0 right-0 z-50 border-t border-stone-200 bg-white shadow-flat-lift">
        <div className="mx-auto max-w-5xl px-6 py-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm font-medium text-stone-800">Enter your email</span>
            <button onClick={() => setState('default')} className="text-xs text-stone-400 hover:text-stone-600">
              ← Back
            </button>
          </div>
          <div className="flex gap-3">
            <input
              type="email"
              value={emailValue}
              onChange={e => { setEmailValue(e.target.value); setEmailError('') }}
              onKeyDown={e => { if (e.key === 'Enter') handleEmailSubmit() }}
              placeholder="you@example.com"
              className="flex-1 border border-stone-300 bg-stone-50 px-3 py-2 text-sm text-stone-900 outline-none focus:border-stone-900"
              autoFocus
            />
            <button
              onClick={handleEmailSubmit}
              disabled={isSubmitting}
              className="bg-stone-900 px-5 py-2 text-sm font-bold text-white disabled:opacity-50"
            >
              {isSubmitting ? 'Sending…' : 'Send PDF →'}
            </button>
          </div>
          {emailError && <p className="mt-2 text-xs text-terracotta-alert">{emailError}</p>}
        </div>
      </div>
    )
  }

  if (state === 'telegram-instruction') {
    return (
      <div className="fixed bottom-0 left-0 right-0 z-50 border-t border-stone-200 bg-white shadow-flat-lift">
        <div className="mx-auto max-w-5xl px-6 py-4">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-sm font-medium text-stone-800">Send to Telegram</span>
            <button onClick={() => setState('default')} className="text-xs text-stone-400 hover:text-stone-600">
              ← Back
            </button>
          </div>
          <p className="mb-3 text-sm text-stone-600">
            <a
              href="https://t.me/voyagerai_mcp_bot"
              target="_blank"
              rel="noopener noreferrer"
              className="font-semibold text-stone-900 underline hover:text-stone-600"
            >
              Open @voyagerai_mcp_bot ↗
            </a>{' '}
            on Telegram and send <code className="bg-stone-100 px-1">/start</code>, then paste your plan ID:
          </p>
          <div className="flex gap-3">
            <code className="flex-1 border border-stone-200 bg-stone-50 px-3 py-2 text-sm text-stone-700 select-all">
              {requestId}
            </code>
            <button
              onClick={() => navigator.clipboard?.writeText(requestId)}
              className="border border-stone-300 px-4 py-2 text-xs font-medium text-stone-700 hover:bg-stone-50"
            >
              Copy ID
            </button>
          </div>
        </div>
      </div>
    )
  }

  // Default state
  return (
    <div className="fixed bottom-0 left-0 right-0 z-50 border-t border-stone-200 bg-white shadow-flat-lift">
      <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
        <div className="flex items-center gap-2">
          <span className="text-base">📨</span>
          <span className="text-sm font-medium text-stone-800 uppercase tracking-wide">
            Send your itinerary
          </span>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => setState('email-input')}
            className="bg-stone-900 px-4 py-2 text-xs font-bold text-white hover:bg-stone-700"
          >
            Email me this plan
          </button>
          <button
            onClick={() => setState('telegram-instruction')}
            className="border border-stone-300 px-4 py-2 text-xs font-medium text-stone-700 hover:bg-stone-50"
          >
            Send to Telegram
          </button>
          <button
            onClick={() => setState('dismissed')}
            title="Dismiss"
            className="ml-1 text-stone-400 hover:text-stone-700 text-lg leading-none"
            aria-label="Dismiss"
          >
            ×
          </button>
        </div>
      </div>
    </div>
  )
}
