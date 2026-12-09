import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { navigate } from '../lib/router.js'
import { load, save } from '../lib/storage.js'
import LibraryMap from '../components/LibraryMap.jsx'
import { AvailabilityBadge, BookThumb, EmptyState, ErrorState, Spinner, formatDate, timeAgo, toast } from '../components/ui.jsx'

function RequestSubmitted({ request, onClose }) {
  const ref = useRef(null)
  useEffect(() => { ref.current?.showModal() }, [])
  return (
    <dialog ref={ref} className="dialog narrow" onClose={onClose} aria-labelledby="req-ok-title">
      <div className="confirm">
        <div className="empty-art small-art" aria-hidden="true">
          <svg viewBox="0 0 120 90"><circle cx="60" cy="45" r="30" fill="#e2f2e6" /><path d="m46 46 10 10 19-21" fill="none" stroke="#1b6b34" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </div>
        <h2 id="req-ok-title">Request submitted</h2>
        <p className="muted">Your availability confirmation request has been submitted. We'll notify you here once a report is reviewed.</p>
        <dl className="facts">
          <dt>Request ID</dt><dd><code>{request.reference}</code></dd>
          <dt>Book</dt><dd>{request.book.title}</dd>
          <dt>Library</dt><dd>{request.library.name}</dd>
          <dt>Status</dt><dd><span className="badge pending">{request.status}</span></dd>
          <dt>Submitted</dt><dd>{formatDate(request.created_at)}</dd>
        </dl>
        <div className="row center">
          <button type="button" onClick={() => navigate(`/requests/${request.reference}`)}>View request</button>
          <button type="button" className="secondary" onClick={() => ref.current.close()}>Keep browsing</button>
        </div>
      </div>
    </dialog>
  )
}

export default function FindLibraries({ book, user, outage, requestSignIn }) {
  const [location, setLocation] = useState(() => load('lastLocation', ''))
  const [params, setParams] = useState(null)
  const [data, setData] = useState(null)
  const [state, setState] = useState({ loading: false, error: null })
  const [activeId, setActiveId] = useState(null)
  const [submitting, setSubmitting] = useState(null)
  const [submitted, setSubmitted] = useState(null)
  const [slow, setSlow] = useState(false)
  const listRefs = useRef({})

  const run = useCallback(async (p) => {
    setParams(p)
    setState({ loading: true, error: null })
    try {
      const res = await api.libraries({ ...p, book_key: book?.key, simulate_outage: outage })
      setData(res)
      setState({ loading: false, error: null })
    } catch (e) {
      setData(null)
      setState({ loading: false, error: e })
    }
  }, [book?.key, outage])

  useEffect(() => {
    if (!state.loading) { setSlow(false); return }
    const t = setTimeout(() => setSlow(true), 5000)
    return () => clearTimeout(t)
  }, [state.loading])

  // Coming back to the page (e.g. after signing in): show the last search again instead of an empty page.
  useEffect(() => {
    const loc = load('lastLocation', '')
    if (book && loc && !params) run({ location: loc })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Re-run the last search when the book, account or outage setting changes.
  useEffect(() => { if (params) run(params) }, [book?.key, user?.username, outage]) // eslint-disable-line react-hooks/exhaustive-deps

  const submit = (e) => {
    e.preventDefault()
    const loc = location.trim()
    if (!loc) return setState({ loading: false, error: { message: 'Enter a street, area or town.' } })
    save('lastLocation', loc)
    run({ location: loc })
  }

  const useMyLocation = () => {
    if (!navigator.geolocation) return setState({ loading: false, error: { message: "Your browser can't share its location. Type an address instead." } })
    setState({ loading: true, error: null })
    navigator.geolocation.getCurrentPosition(
      (pos) => run({ lat: pos.coords.latitude.toFixed(5), lon: pos.coords.longitude.toFixed(5) }),
      () => setState({ loading: false, error: { message: "We couldn't get your location. Allow location access or type an address." } }),
      { timeout: 10000 },
    )
  }

  const requestConfirmation = async (lib) => {
    if (!user) {
      toast('Sign in or create an account to request a confirmation.', 'info')
      return requestSignIn()
    }
    setSubmitting(lib.osm_id)
    try {
      const req = await api.createRequest(
        { key: book.key, title: book.title, authors: book.authors, first_publish_year: book.first_publish_year, cover_url: book.cover_url, source_url: book.source_url },
        { osm_id: lib.osm_id, name: lib.name, address: lib.address, latitude: lib.latitude, longitude: lib.longitude, source_url: lib.source_url },
      )
      setSubmitted(req)
      run(params)
    } catch (e) {
      toast(e.message, 'err')
      if (e.data?.reference) run(params)
    } finally {
      setSubmitting(null)
    }
  }

  const selectFromMap = useCallback((id) => {
    setActiveId(id)
    listRefs.current[id]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [])

  if (!book) {
    return (
      <section className="section">
        <EmptyState art="books" title="Choose a book first"
          action={<button type="button" onClick={() => navigate('/')}>Discover books</button>}>
          Pick the book you want, then we'll look for libraries near you.
        </EmptyState>
      </section>
    )
  }

  return (
    <section className="section">
      <div className="section-head">
        <div>
          <p className="eyebrow">Within 5 miles</p>
          <h2>Find Libraries</h2>
        </div>
      </div>

      <div className="selected-book">
        <BookThumb book={book} />
        <div>
          <strong>{book.title}</strong>
          <span className="muted small">{book.authors?.length ? book.authors.join(', ') : 'Author not listed'}{book.first_publish_year ? ` · ${book.first_publish_year}` : ''}</span>
        </div>
        <a href="#/" className="small">Change book</a>
      </div>

      <form className="locbar" onSubmit={submit}>
        <div className="searchbar compact">
          <svg className="sb-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-6-6.2-6-11a6 6 0 1 1 12 0c0 4.8-6 11-6 11z" /><circle cx="12" cy="10" r="2.2" /></svg>
          <input aria-label="Location" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Enter a street, area or town — e.g. Westlands, Nairobi" />
          <button type="submit" className="icon-btn" disabled={state.loading}>Search</button>
        </div>
        <button type="button" className="link" onClick={useMyLocation} disabled={state.loading}>Use my current location</button>
      </form>

      {state.loading && <Spinner label={slow ? 'Still searching… OpenStreetMap is busy right now, so this can take up to half a minute.' : 'Finding libraries…'} />}
      {state.error && <ErrorState error={state.error} onRetry={params ? () => run(params) : undefined} />}

      {data && !state.loading && (
        data.libraries.length === 0 ? (
          <EmptyState art="pin" title="No libraries within 5 miles">
            We couldn't find any libraries within 5 miles of {data.origin.label.split(',').slice(0, 2).join(',')}. Try a different or more central location.
          </EmptyState>
        ) : (
          <>
            <p className="muted small results-meta">
              {data.libraries.length} {data.libraries.length === 1 ? 'library' : 'libraries'} within {data.radius_miles} miles of {data.origin.label.split(',').slice(0, 3).join(',')}
            </p>
            <div className="lib-layout">
              <div className="lib-list">
                {data.libraries.map((lib) => {
                  const a = lib.availability
                  const unknown = a.status === 'Unknown'
                  return (
                    <article key={lib.osm_id} ref={(el) => { listRefs.current[lib.osm_id] = el }}
                      className={`lib-card ${activeId === lib.osm_id ? 'active' : ''}`} onMouseEnter={() => setActiveId(lib.osm_id)}>
                      <div className="lib-dist"><strong>{lib.distance_miles.toFixed(1)}</strong><span>miles</span></div>
                      <div className="lib-main">
                        <h3>{lib.name}</h3>
                        <p className="muted small">{lib.address || 'Address not listed'}</p>
                        <div className="avail"><AvailabilityBadge availability={a} /><span className="muted small">{a.basis}</span></div>
                        {a.source === 'catalogue' && (
                          <p className="small catalogue-line">
                            Checked {timeAgo(a.checked_at)} ·{' '}
                            <a href={a.record_url} target="_blank" rel="noreferrer">View in {a.catalogue_name} catalogue ↗</a>
                          </p>
                        )}
                        <div className="lib-actions">
                          <a href={lib.source_url} target="_blank" rel="noreferrer" className="small">View on OpenStreetMap ↗</a>
                          {unknown && lib.my_pending_request && (
                            <a href={`#/requests/${lib.my_pending_request}`} className="small">Your request {lib.my_pending_request} is pending →</a>
                          )}
                          {unknown && !lib.my_pending_request && (
                            <button type="button" className="secondary" disabled={submitting === lib.osm_id} onClick={() => requestConfirmation(lib)}>
                              {submitting === lib.osm_id ? 'Submitting…' : 'Request availability confirmation'}
                            </button>
                          )}
                        </div>
                      </div>
                    </article>
                  )
                })}
              </div>
              <div className="map-wrap">
                <LibraryMap origin={data.origin} libraries={data.libraries} activeId={activeId} onSelect={selectFromMap} />
              </div>
            </div>
          </>
        )
      )}

      {!data && !state.loading && !state.error && (
        <EmptyState art="pin" title="Where are you?">Enter a location to see libraries within 5 miles.</EmptyState>
      )}

      {submitted && <RequestSubmitted request={submitted} onClose={() => setSubmitted(null)} />}
    </section>
  )
}
