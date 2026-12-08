import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { BookThumb, DemoTag, EmptyState, ErrorState, Spinner, formatDate, toast } from '../components/ui.jsx'

const EVIDENCE_TYPES = [
  ['shelf_check', 'Checked the shelf in person'],
  ['staff', 'Spoke with library staff'],
  ['catalogue_screen', "Saw it on the library's own catalogue terminal"],
  ['other', 'Other'],
]

const SAMPLE = 'DEMO EVIDENCE (fictional): checked the shelf on a weekday visit — one copy on the shelf, call number 823.914 ACH.'

function ReportForm({ request, user, onDone, onCancel }) {
  const [form, setForm] = useState({ reported_availability: '', evidence_type: '', evidence_notes: '' })
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    const errs = {}
    if (!form.reported_availability) errs.reported_availability = 'Choose what you found.'
    if (!form.evidence_type) errs.evidence_type = 'Choose how you checked.'
    if (form.evidence_notes.trim().length < 10) errs.evidence_notes = 'Add a short note (at least 10 characters).'
    setErrors(errs)
    if (Object.keys(errs).length) return
    setBusy(true)
    try {
      await api.contribute(request.reference, form)
      toast('Report submitted. It will appear publicly only after a reviewer approves it.')
      onDone()
    } catch (err) {
      toast(err.message, 'err')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="panel report-form" onSubmit={submit} noValidate>
      <div className="notice-demo">
        <DemoTag /> Reports here use fictional demonstration evidence. They do not come from the real library.
      </div>
      <dl className="facts">
        <dt>Request</dt><dd><code>{request.reference}</code></dd>
        <dt>Book</dt><dd>{request.book.title}</dd>
        <dt>Library</dt><dd>{request.library.name}<span className="muted small"> · {request.library.address || 'Address not listed'}</span></dd>
        <dt>Reporting as</dt><dd>{user.name} (Contributor)</dd>
      </dl>

      <fieldset>
        <legend>What did you find?</legend>
        <div className="seg">
          {['Available', 'Unavailable'].map((v) => (
            <label key={v} className={form.reported_availability === v ? 'on' : ''}>
              <input type="radio" name="avail" value={v} checked={form.reported_availability === v} onChange={set('reported_availability')} />
              {v === 'Available' ? 'On the shelf / available' : 'Not available'}
            </label>
          ))}
        </div>
        {errors.reported_availability && <p className="field-error">{errors.reported_availability}</p>}
      </fieldset>

      <label htmlFor="etype">How did you check?</label>
      <select id="etype" value={form.evidence_type} onChange={set('evidence_type')}>
        <option value="">Choose…</option>
        {EVIDENCE_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
      {errors.evidence_type && <p className="field-error">{errors.evidence_type}</p>}

      <label htmlFor="enotes">Evidence and notes</label>
      <textarea id="enotes" rows="3" value={form.evidence_notes} onChange={set('evidence_notes')} maxLength={2000}
        placeholder="What you saw, when, and where (e.g. shelf, call number, staff name)" />
      {errors.evidence_notes && <p className="field-error">{errors.evidence_notes}</p>}
      <button type="button" className="link left" onClick={() => setForm({ ...form, evidence_notes: SAMPLE, evidence_type: form.evidence_type || 'shelf_check' })}>
        Use sample demonstration evidence
      </button>

      <div className="row">
        <button type="submit" disabled={busy}>{busy ? 'Submitting…' : 'Submit report for review'}</button>
        <button type="button" className="secondary" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  )
}

export default function Contribute({ user }) {
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [active, setActive] = useState(null)
  const load = () => { setError(null); api.openRequests().then(setItems).catch(setError) }
  useEffect(load, [])

  return (
    <section className="section">
      <div className="section-head">
        <div>
          <p className="eyebrow">Contributors</p>
          <h2>Open Availability Requests</h2>
        </div>
      </div>
      <p className="muted lead">Readers have asked whether these libraries have a book. Check and report what you find. Your report is reviewed before anyone sees it.</p>
      {error && <ErrorState error={error} onRetry={load} />}
      {!items && !error && <Spinner />}
      {items?.length === 0 && <EmptyState art="check" title="Nothing to check right now">New requests from readers will appear here.</EmptyState>}

      <div className="req-list">
        {items?.map((r) => (
          <div key={r.reference}>
            <article className={`req-card static ${active === r.reference ? 'active' : ''}`}>
              <BookThumb book={r.book} />
              <div className="req-main">
                <h3>{r.book.title}</h3>
                <p className="muted small">{r.library.name} · requested by {r.requester_name}</p>
                <p className="muted small">{formatDate(r.created_at)} · <code>{r.reference}</code></p>
              </div>
              <div className="req-meta">
                {r.i_have_pending_report
                  ? <span className="badge pending">Your report is under review</span>
                  : <button type="button" onClick={() => setActive(active === r.reference ? null : r.reference)}>{active === r.reference ? 'Close' : 'Report availability'}</button>}
              </div>
            </article>
            {active === r.reference && (
              <ReportForm request={r} user={user} onCancel={() => setActive(null)} onDone={() => { setActive(null); load() }} />
            )}
          </div>
        ))}
      </div>
    </section>
  )
}
