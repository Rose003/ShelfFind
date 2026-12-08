import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { BookThumb, DemoTag, EmptyState, ErrorState, Spinner, StatusBadge, formatDate } from '../components/ui.jsx'

export default function RequestDetail({ reference, user }) {
  const [r, setR] = useState(null)
  const [error, setError] = useState(null)
  const load = () => { setError(null); api.getRequest(reference).then(setR).catch(setError) }
  useEffect(load, [reference])

  if (error?.status === 404) return <section className="section"><EmptyState art="inbox" title="Request not found">We couldn't find {reference}.</EmptyState></section>
  if (error) return <section className="section"><ErrorState error={error} onRetry={load} /></section>
  if (!r) return <section className="section"><Spinner /></section>

  const isStaff = user.role === 'contributor' || user.role === 'reviewer'
  const approved = r.contributions.find((c) => c.review_status === 'Approved')
  // Readers only see reports once approved; staff see the full history.
  const visible = isStaff ? r.contributions : r.contributions.filter((c) => c.review_status === 'Approved')
  const pendingCount = r.contributions.filter((c) => c.review_status === 'Pending').length
  const rejectedCount = r.contributions.filter((c) => c.review_status === 'Rejected').length

  return (
    <section className="section">
      <a href={{ contributor: '#/contribute', reviewer: '#/review' }[user.role] || '#/requests'} className="small back">
        ← {{ contributor: 'Contribute', reviewer: 'Review' }[user.role] || 'My Requests'}
      </a>
      <div className="section-head">
        <div>
          <p className="eyebrow">Availability request</p>
          <h2>{r.reference}</h2>
        </div>
        <StatusBadge status={r.status} />
      </div>

      <div className="detail-grid">
        <div className="panel">
          <p className="menu-label">Book</p>
          <div className="selected-book flat">
            <BookThumb book={r.book} />
            <div>
              <strong>{r.book.title}</strong>
              <span className="muted small">{r.book.author || 'Author not listed'}{r.book.first_publication_year ? ` · ${r.book.first_publication_year}` : ''}</span>
              <a href={r.book.source_url} target="_blank" rel="noreferrer" className="small">Open Library ↗</a>
            </div>
          </div>
          <p className="menu-label">Library</p>
          <p><strong>{r.library.name}</strong><br /><span className="muted small">{r.library.address || 'Address not listed'}</span><br />
            <a href={r.library.source_url} target="_blank" rel="noreferrer" className="small">OpenStreetMap ↗</a></p>
          <p className="menu-label">Requested by</p>
          <p>{r.requester_name}</p>
        </div>

        <div className="panel">
          <p className="menu-label">Availability</p>
          {r.status === 'Approved' ? (
            <div className={`outcome ${r.confirmed_availability === 'Available' ? 'ok' : 'no'}`}>
              <strong>{r.confirmed_availability === 'Available' ? 'Reported available' : 'Reported unavailable'}</strong>
              <span>Contributor-reported and approved by a reviewer — not a live catalogue check. Availability can change, so consider contacting the library before you go.</span>
            </div>
          ) : (
            <div className="outcome unknown">
              <strong>Unknown</strong>
              <span>{pendingCount ? 'A report has been received and is being reviewed. It will only be shown here once approved.' : 'Waiting for a contributor to check this library.'}</span>
            </div>
          )}

          <p className="menu-label">History</p>
          <ol className="timeline">
            <li><span className="dot" />Request submitted <span className="muted small">{formatDate(r.created_at)}</span></li>
            {!isStaff && rejectedCount > 0 && r.status !== 'Approved' && (
              <li><span className="dot muted-dot" />{rejectedCount === 1 ? 'A report was' : `${rejectedCount} reports were`} not approved; still waiting for a verified report</li>
            )}
            {visible.slice().reverse().map((c) => (
              <li key={c.id}>
                <span className={`dot ${c.review_status === 'Approved' ? 'ok-dot' : c.review_status === 'Rejected' ? 'no-dot' : ''}`} />
                Report from {c.contributor_name}: <strong>{c.reported_availability}</strong> <StatusBadge status={c.review_status} />
                <span className="muted small"> {formatDate(c.created_at)}</span>
                <div className="evidence">
                  <span className="small">{c.evidence_type_label}</span> {c.is_demo_evidence && <DemoTag />}
                  <p className="small">{c.evidence_notes}</p>
                  {c.reviewed_by_name && (
                    <p className="muted small">{c.review_status} by {c.reviewed_by_name} · {formatDate(c.reviewed_at)}{c.review_note ? ` — “${c.review_note}”` : ''}</p>
                  )}
                </div>
              </li>
            ))}
            {approved && <li><span className="dot ok-dot" />Request approved <span className="muted small">{formatDate(approved.reviewed_at)}</span></li>}
          </ol>
        </div>
      </div>
    </section>
  )
}
