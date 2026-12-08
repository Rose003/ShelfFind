import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { BookThumb, DemoTag, EmptyState, ErrorState, Spinner, StatusBadge, formatDate, toast } from '../components/ui.jsx'

function ReviewCard({ c, onDone }) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(null)
  const r = c.request

  const act = async (decision) => {
    setBusy(decision)
    try {
      if (decision === 'approve') await api.approve(c.id, note)
      else await api.reject(c.id, note)
      toast(decision === 'approve'
        ? `Approved. ${r.requester_name} has been notified about ${r.reference}.`
        : `Rejected. ${r.reference} stays open for another report.`)
      onDone()
    } catch (e) {
      toast(e.message, 'err')
      setBusy(null)
    }
  }

  return (
    <article className="review-card">
      <header>
        <div className="selected-book flat">
          <BookThumb book={r.book} />
          <div>
            <strong>{r.book.title}</strong>
            <span className="muted small">{r.book.author || 'Author not listed'}</span>
            <a href={r.book.source_url} target="_blank" rel="noreferrer" className="small">Open Library ↗</a>
          </div>
        </div>
        <div className="review-ref">
          <a href={`#/requests/${r.reference}`}><code>{r.reference}</code></a>
          <StatusBadge status={c.review_status} />
        </div>
      </header>

      <dl className="facts">
        <dt>Library</dt><dd>{r.library.name} · <a href={r.library.source_url} target="_blank" rel="noreferrer" className="small">OpenStreetMap ↗</a></dd>
        <dt>Requested by</dt><dd>{r.requester_name} · {formatDate(r.created_at)}</dd>
        <dt>Reported by</dt><dd>{c.contributor_name} · {formatDate(c.created_at)}</dd>
        <dt>Reported</dt><dd><span className={`badge ${c.reported_availability === 'Available' ? 'ok' : 'no'}`}>{c.reported_availability}</span></dd>
        <dt>Evidence</dt>
        <dd>
          <span className="small">{c.evidence_type_label}</span> {c.is_demo_evidence && <DemoTag />}
          <blockquote>{c.evidence_notes}</blockquote>
        </dd>
        {c.review_status !== 'Pending' && (
          <><dt>Decision</dt><dd>{c.review_status} by {c.reviewed_by_name} · {formatDate(c.reviewed_at)}{c.review_note && ` — “${c.review_note}”`}</dd></>
        )}
      </dl>

      {c.review_status === 'Pending' && (
        <div className="review-actions">
          <input aria-label="Review note (optional)" placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          <button type="button" disabled={!!busy} onClick={() => act('approve')}>{busy === 'approve' ? 'Approving…' : 'Approve'}</button>
          <button type="button" className="secondary" disabled={!!busy} onClick={() => act('reject')}>{busy === 'reject' ? 'Rejecting…' : 'Reject'}</button>
        </div>
      )}
    </article>
  )
}

export default function Review() {
  const [tab, setTab] = useState('Pending')
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const load = (t = tab) => { setItems(null); setError(null); api.reviewQueue(t).then(setItems).catch(setError) }
  useEffect(() => load(tab), [tab]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <section className="section">
      <div className="section-head">
        <div>
          <p className="eyebrow">Reviewers</p>
          <h2>Review Reports</h2>
        </div>
      </div>
      <div className="tabs" role="tablist">
        {['Pending', 'Approved', 'Rejected'].map((t) => (
          <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>
      {error && <ErrorState error={error} onRetry={() => load()} />}
      {!items && !error && <Spinner />}
      {items?.length === 0 && (
        <EmptyState art="check" title={tab === 'Pending' ? 'No reports waiting for review' : `No ${tab.toLowerCase()} reports yet`}>
          {tab === 'Pending' && 'Contributor reports appear here as they are submitted.'}
        </EmptyState>
      )}
      <div className="review-list">
        {items?.map((c) => <ReviewCard key={c.id} c={c} onDone={() => load()} />)}
      </div>
    </section>
  )
}
