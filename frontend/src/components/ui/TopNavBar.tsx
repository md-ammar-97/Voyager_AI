import { Link, useLocation } from 'react-router-dom'
import { LocaleSelector } from './LocaleSelector'

export function TopNavBar() {
  const location = useLocation()
  const isLanding = location.pathname === '/'

  const scrollToSection = (id: string) => {
    const el = document.getElementById(id)
    if (el) el.scrollIntoView({ behavior: 'smooth' })
  }

  return (
    <header className="fixed top-0 left-0 right-0 z-40 flex items-center justify-between px-margin-desktop py-4 bg-surface-white border-b border-outline">
      <Link to="/" className="font-serif text-xl tracking-tight text-primary">
        Voyager AI
      </Link>

      <nav className="hidden md:flex items-center gap-6">
        <Link
          to="/itineraries"
          className={`text-body-sm font-medium tracking-wide uppercase ${
            location.pathname === '/itineraries'
              ? 'text-primary'
              : 'text-on-surface-variant hover:text-primary'
          }`}
        >
          My Itineraries
        </Link>

        {isLanding ? (
          <>
            <button
              onClick={() => scrollToSection('mcp')}
              className="text-body-sm font-medium tracking-wide uppercase text-on-surface-variant hover:text-primary"
            >
              Connect AI
            </button>
            <button
              onClick={() => scrollToSection('how-it-works')}
              className="text-body-sm font-medium tracking-wide uppercase text-on-surface-variant hover:text-primary"
            >
              How It Works
            </button>
            <LocaleSelector />
            <button
              onClick={() => scrollToSection('plan')}
              className="px-4 py-2 bg-primary text-white text-label font-semibold tracking-widest uppercase hover:bg-on-surface transition-colors"
            >
              Plan Trip
            </button>
          </>
        ) : (
          <>
            <LocaleSelector />
            <Link
              to="/"
              className="px-4 py-2 bg-primary text-white text-label font-semibold tracking-widest uppercase hover:bg-on-surface transition-colors"
            >
              ← New Trip
            </Link>
          </>
        )}
      </nav>
    </header>
  )
}
