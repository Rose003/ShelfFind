import { useEffect, useState } from 'react'

export function formatDate(iso, withTime = true) {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleString(undefined, withTime
    ? { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }
    : { day: 'numeric', month: 'short', year: 'numeric' })
}

export function Spinner({ label = 'Loading…' }) {
  return <p className="loading" role="status"><span className="spinner" aria-hidden="true" />{label}</p>
}

export function StatusBadge({ status }) {
  const cls = { Pending: 'pending', Approved: 'ok', Rejected: 'no' }[status] || 'unknown'
  return <span className={`badge ${cls}`}>{status}</span>
}

const SOURCE_LABEL = { contributor: ' · contributor-reported', catalogue: ' · live catalogue' }

export function AvailabilityBadge({ availability }) {
  const { status, source } = availability
  const suffix = SOURCE_LABEL[source] || ''
  if (status === 'Available') return <span className="badge ok">{source === 'catalogue' && <span className="live-dot" aria-hidden="true" />}Available{suffix}</span>
  if (status === 'Unavailable') return <span className="badge no">{source === 'catalogue' && <span className="live-dot" aria-hidden="true" />}Unavailable{suffix}</span>
  return <span className="badge unknown">Unknown</span>
}

export function timeAgo(iso) {
  if (!iso) return ''
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  return `${Math.round(s / 3600)} h ago`
}

export function DemoTag({ children = 'Demonstration data' }) {
  return <span className="badge demo">{children}</span>
}

/** Cover image from its source site; falls back to a neutral placeholder if the link is missing or fails. */
export function CoverImage({ src, alt = '', className = '', label = 'No cover' }) {
  const [state, setState] = useState('loading') // loading | loaded | failed
  useEffect(() => setState('loading'), [src])
  if (!src || state === 'failed') return <div className={`nocover ${className}`} role={alt ? 'img' : undefined} aria-label={alt || undefined}>{label}</div>
  return (
    <img src={src} alt={alt} className={`cover-img ${state} ${className}`} loading="lazy" decoding="async" referrerPolicy="no-referrer"
      onLoad={() => setState('loaded')} onError={() => setState('failed')} />
  )
}

export function BookThumb({ book, size = 'sm' }) {
  return (
    <div className={`thumb thumb-${size}`}>
      <CoverImage src={book?.cover_url} label="📖" />
    </div>
  )
}

const ART = {
  books: (
    <svg viewBox="0 0 120 90" aria-hidden="true">
      <rect x="18" y="20" width="16" height="58" rx="2" fill="#2f4858" />
      <rect x="36" y="12" width="14" height="66" rx="2" fill="#c8323c" />
      <rect x="52" y="26" width="18" height="52" rx="2" fill="#d9a441" />
      <rect x="74" y="18" width="12" height="60" rx="2" fill="#6b8f71" transform="rotate(10 80 48)" />
      <rect x="8" y="78" width="104" height="4" rx="2" fill="#cfc8bb" />
    </svg>
  ),
  pin: (
    <svg viewBox="0 0 120 90" aria-hidden="true">
      <ellipse cx="60" cy="80" rx="28" ry="5" fill="#e2ddd3" />
      <path d="M60 78s-22-22-22-40a22 22 0 1 1 44 0c0 18-22 40-22 40z" fill="#c8323c" />
      <circle cx="60" cy="38" r="8" fill="#fff" />
    </svg>
  ),
  inbox: (
    <svg viewBox="0 0 120 90" aria-hidden="true">
      <rect x="22" y="22" width="76" height="52" rx="6" fill="#fff" stroke="#cfc8bb" strokeWidth="3" />
      <path d="M22 52h22l6 10h20l6-10h22" fill="none" stroke="#cfc8bb" strokeWidth="3" />
      <circle cx="88" cy="22" r="9" fill="#c8323c" />
    </svg>
  ),
  check: (
    <svg viewBox="0 0 120 90" aria-hidden="true">
      <circle cx="60" cy="45" r="30" fill="#e2f2e6" />
      <path d="m46 46 10 10 19-21" fill="none" stroke="#1b6b34" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  lock: (
    <svg viewBox="0 0 120 90" aria-hidden="true">
      <rect x="38" y="38" width="44" height="36" rx="6" fill="#2f4858" />
      <path d="M48 38V30a12 12 0 0 1 24 0v8" fill="none" stroke="#2f4858" strokeWidth="6" />
      <circle cx="60" cy="56" r="5" fill="#fff" />
    </svg>
  ),
}

export function EmptyState({ art = 'books', title, children, action }) {
  return (
    <div className="empty">
      <div className="empty-art">{ART[art]}</div>
      <h3>{title}</h3>
      {children && <div className="muted">{children}</div>}
      {action && <div className="empty-action">{action}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="error-state" role="alert">
      <div>
        {error.simulated && <span className="badge demo">Simulated outage</span>}
        <p>{error.message}</p>
      </div>
      {onRetry && <button type="button" className="secondary" onClick={onRetry}>Try again</button>}
    </div>
  )
}

// ---------- toasts ----------
let pushToast = () => {}
export const toast = (message, kind = 'ok') => pushToast({ id: Math.random(), message, kind })

export function Toasts() {
  const [items, setItems] = useState([])
  useEffect(() => {
    pushToast = (t) => {
      setItems((xs) => [...xs, t].slice(-3))
      setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== t.id)), 4500)
    }
    return () => { pushToast = () => {} }
  }, [])
  return (
    <div className="toasts" aria-live="polite">
      {items.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.message}</div>)}
    </div>
  )
}
