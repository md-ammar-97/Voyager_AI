import { useEffect, useRef, useState } from 'react'
import {
  getStoredLocale,
  setStoredLocale,
  SUPPORTED_LOCALES,
  type LocaleCode,
} from '../../utils/locale'

export function LocaleSelector() {
  const [open, setOpen] = useState(false)
  const [current, setCurrent] = useState<LocaleCode>(getStoredLocale)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleClick = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  const select = (code: LocaleCode) => {
    setCurrent(code)
    setStoredLocale(code)
    setOpen(false)
    window.dispatchEvent(
      new CustomEvent('voyager:locale-change', { detail: { locale: code } }),
    )
  }

  const currentLocale = SUPPORTED_LOCALES.find((locale) => locale.code === current)!

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1.5 text-body-sm text-on-surface-variant hover:text-primary transition-colors"
        aria-label="Language selector"
        aria-expanded={open}
      >
        <span>{currentLocale.flag}</span>
        <span className="uppercase tracking-widest text-label">{current}</span>
        <span className="material-symbols-outlined text-sm">expand_more</span>
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-2 z-50 bg-surface-white border border-outline shadow-xl min-w-[200px]">
          <p className="px-3 pt-2.5 pb-1 text-xs text-on-surface-variant leading-snug border-b border-outline">
            Sets the <strong>language of your generated itinerary</strong> - not the app UI.
          </p>
          {SUPPORTED_LOCALES.map((locale) => (
            <button
              key={locale.code}
              onClick={() => select(locale.code)}
              className={`w-full flex items-center gap-3 px-3 py-2 text-body-sm text-left hover:bg-surface-container transition-colors ${
                locale.code === current ? 'text-primary font-semibold' : 'text-on-surface'
              }`}
            >
              <span>{locale.flag}</span>
              <span>{locale.label}</span>
              {locale.code === current && (
                <span className="ml-auto material-symbols-outlined text-sm text-primary">check</span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
