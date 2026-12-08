import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { navigate } from '../lib/router.js'
import { BookThumb, EmptyState, ErrorState, Spinner, StatusBadge, formatDate } from '../components/ui.jsx'

export function requestSummary(r) {
  if (r.status === 'Approved') {
    return `Contributor-reported: ${r.confirmed_availability === 'Available' ? 'available' : 'not available'}`
  }
  if (r.awaiting_review) return 'A report has been received and is being reviewed'
  return 'Waiting for a contributor to check'
}

export default function MyRequests() {
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const load = () => { setError(null); api.myRequests().then(setItems).catch(setError) }
  useEffect(load, [])

  return (
    <section className="section">
      <div className="section-head">
        <div>
          <p className="eyebrow">Availability checks</p>
          <h2>My Requests</h2>
        </div>
      </div>
      {error && <ErrorState error={error} onRetry={load} />}
      {!items && !error && <Spinner />}
      {items?.length === 0 && (
        <EmptyState art="inbox" title="No requests yet" action={<button type="button" onClick={() => navigate('/')}>Discover books</button>}>
          When a library's availability is unknown, you can ask for it to be checked. Your requests will appear here.
        </EmptyState>
      )}
      <div className="req-list">
        {items?.map((r) => (
          <a key={r.reference} href={`#/requests/${r.reference}`} className="req-card">
            <BookThumb book={r.book} />
            <div className="req-main">
              <h3>{r.book.title}</h3>
              <p className="muted small">{r.library.name}</p>
              <p className="small">{requestSummary(r)}</p>
            </div>
            <div className="req-meta">
              <StatusBadge status={r.status} />
              <code>{r.reference}</code>
              <span className="muted small">{formatDate(r.created_at, false)}</span>
            </div>
          </a>
        ))}
      </div>
    </section>
  )
}
