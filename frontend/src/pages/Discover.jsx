import { memo, useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { navigate } from '../lib/router.js'
import { load, save } from '../lib/storage.js'
import CoverReader from '../components/CoverReader.jsx'
import { preloadOcr } from '../ocr.js'
import { CoverImage, EmptyState, ErrorState, Spinner } from '../components/ui.jsx'
import { FEATURED } from '../lib/featured.js'

const DEBOUNCE_MS = 350

function BookDetails({ book, onClose, onFind }) {
  const ref = useRef(null)
  useEffect(() => { ref.current?.showModal() }, [])
  return (
    <dialog ref={ref} className="dialog" onClose={onClose} aria-labelledby="book-dialog-title">
      <div className="book-detail">
        <div className="cover large">
          <CoverImage src={book.cover_url?.replace('-M.jpg', '-L.jpg')} alt={`Cover of ${book.title}`} label="No cover available" />
        </div>
        <div>
          <p className="eyebrow">Book details</p>
          <h2 id="book-dialog-title">{book.title}</h2>
          <dl className="facts">
            <dt>Author</dt><dd>{book.authors.length ? book.authors.join(', ') : <span className="muted">Not listed</span>}</dd>
            <dt>First published</dt><dd>{book.first_publish_year ?? <span className="muted">Not listed</span>}</dd>
            <dt>Record</dt><dd><a href={book.source_url} target="_blank" rel="noreferrer">View on Open Library ↗</a></dd>
          </dl>
          <div className="row">
            <button type="button" onClick={onFind}>Find libraries nearby</button>
            <button type="button" className="secondary" onClick={() => ref.current.close()}>Close</button>
          </div>
        </div>
      </div>
    </dialog>
  )
}

/** Decorative covers either side of the hero. Defined at module level so the images aren't rebuilt on each keystroke. */
const FanSide = memo(function FanSide({ side, covers, onDetails, onFeatured }) {
  const live = side === 'left' ? covers.slice(0, 2) : covers.slice(2, 4)
  const featured = side === 'left' ? FEATURED.slice(0, 2) : FEATURED.slice(2, 4)
  return (
    <div className={`fan fan-${side}`}>
      {live.length
        ? live.map((b, i) => (
          <button type="button" key={b.key} className={`fan-book f${i}`} onClick={() => onDetails(b)} aria-label={`Details for ${b.title}`}>
            <CoverImage src={b.cover_url} label="" />
          </button>
        ))
        : featured.map((f, i) => (
          <button type="button" key={f.title} className={`fan-book f${i}`} onClick={() => onFeatured(f.title)}
            title={`${f.title} — ${f.author}`} aria-label={`Search for ${f.title} by ${f.author}`}>
            <CoverImage src={f.cover} label="" />
          </button>
        ))}
    </div>
  )
}, (a, b) => a.side === b.side && a.covers.map((c) => c.key).join() === b.covers.map((c) => c.key).join())

export default function Discover({ outage, book: selected, setBook }) {
  const [query, setQuery] = useState(() => load('lastQuery', ''))
  const [isbn, setIsbn] = useState('')
  const [results, setResults] = useState([])
  const [state, setState] = useState({ loading: false, error: null, searched: false })
  const [reader, setReader] = useState(null) // { mode: 'upload' | 'camera', file }
  const [details, setDetails] = useState(null)
  const [attempt, setAttempt] = useState(0)
  const controller = useRef(null)
  const resultsRef = useRef(null)

  // Live search: debounced, stale requests cancelled so older answers never replace newer ones.
  useEffect(() => {
    const q = query.trim()
    save('lastQuery', q || null)
    if (!isbn && q.length < 3) {
      controller.current?.abort()
      setResults([])
      setState({ loading: false, error: null, searched: false })
      return
    }
    const timer = setTimeout(async () => {
      controller.current?.abort()
      const ac = new AbortController()
      controller.current = ac
      setState((s) => ({ ...s, loading: true, error: null }))
      try {
        const data = await api.searchBooks({ ...(isbn ? { isbn } : { q }), simulate_outage: outage }, ac.signal)
        setResults(data.results)
        setState({ loading: false, error: null, searched: true })
      } catch (e) {
        if (e.name === 'AbortError') return
        setResults([])
        setState({ loading: false, error: e, searched: true })
      }
    }, isbn ? 0 : DEBOUNCE_MS)
    return () => clearTimeout(timer)
  }, [query, isbn, outage, attempt])

  const searchFromCover = useCallback((title) => {
    setIsbn('')
    setQuery(title)
    setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' }), 400)
  }, [])
  const searchIsbn = useCallback((code) => {
    setQuery(`ISBN ${code}`)
    setIsbn(code)
    setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' }), 400)
  }, [])

  const onUpload = (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (file) setReader({ mode: 'upload', file })
  }

  const findNearby = (b) => {
    setBook(b)
    setDetails(null)
    navigate('/libraries')
  }

  // Hero shows covers from the current results; before a search, real covers of featured titles (click to search).
  const resultCovers = results.filter((b) => b.cover_url).slice(0, 4)

  return (
    <>
      <section className="hero">
        <FanSide side="left" covers={resultCovers} onDetails={setDetails} onFeatured={searchFromCover} />
        <div className="hero-inner">
          <p className="eyebrow">Discover · Borrow · Read</p>
          <h1>Identify a Book, <span className="accent">Find</span> It Nearby</h1>
          <p className="hero-sub">Search by title or author, or snap the cover. Then see which libraries near you might have it.</p>

          <div className="searchbar">
            <svg className="sb-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
            <input aria-label="Search by title, author or ISBN" value={query}
              onChange={(e) => { setIsbn(''); setQuery(e.target.value) }}
              placeholder="Search by title, author or ISBN" autoComplete="off" />
            <label className="icon-btn" title="Upload a cover photo" onPointerDown={preloadOcr}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="9" cy="10" r="2" /><path d="m21 16-5-5-8 8" /></svg>
              <span>Upload</span>
              <input type="file" accept="image/jpeg,image/png,image/webp" onChange={onUpload} hidden />
            </label>
            <button type="button" className="icon-btn" title="Scan a cover with your camera"
              onPointerDown={preloadOcr} onClick={() => setReader((r) => (r?.mode === 'camera' ? null : { mode: 'camera' }))} aria-pressed={reader?.mode === 'camera'}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3v11H4z" /><circle cx="12" cy="13" r="3.5" /></svg>
              <span>Scan</span>
            </button>
          </div>

          {reader && (
            <CoverReader key={reader.mode + (reader.file?.name || '')} mode={reader.mode} file={reader.file}
              onClose={() => setReader(null)} onSearch={searchFromCover} onIsbn={searchIsbn} outage={outage} />
          )}
        </div>
        <FanSide side="right" covers={resultCovers} onDetails={setDetails} onFeatured={searchFromCover} />
      </section>

      <section className="steps" aria-label="How it works">
        {[
          ['Discover', 'Search, upload or scan a cover', <g key="i"><path d="M5 4h10l4 4v12H5z" /><path d="M15 4v4h4M8 12h8M8 16h5" /></g>],
          ['Locate', 'Libraries within 5 miles', <g key="l"><path d="M12 21s-6-6.2-6-11a6 6 0 1 1 12 0c0 4.8-6 11-6 11z" /><circle cx="12" cy="10" r="2.2" /></g>],
          ['Ask', 'Request a check when unsure', <g key="r"><path d="M4 5h16v11H8l-4 4z" /><path d="M9 10h6" /></g>],
          ['Get updates', 'Hear back once it is verified', <g key="c"><path d="M6 16V11a6 6 0 1 1 12 0v5l2 2H4z" /><path d="M10 20a2 2 0 0 0 4 0" /></g>],
        ].map(([t, d, icon]) => (
          <div key={t} className="step">
            <svg viewBox="0 0 24 24" aria-hidden="true">{icon}</svg>
            <strong>{t}</strong>
            <span>{d}</span>
          </div>
        ))}
      </section>

      <section className="section" ref={resultsRef}>
        <div className="section-head">
          <div>
            <p className="eyebrow">From Open Library</p>
            <h2>{state.searched ? 'Top Matches' : 'Start With a Title'}</h2>
          </div>
          {state.searched && !state.error && results.length > 0 && <span className="muted small">Showing {results.length} best matches</span>}
        </div>

        <div aria-live="polite">
          {state.loading && <Spinner label="Searching Open Library…" />}
          {state.error && <ErrorState error={state.error} onRetry={() => setAttempt((n) => n + 1)} />}
          {!state.loading && !state.error && state.searched && results.length === 0 && (
            <EmptyState art="books" title={`No books matched “${query.trim()}”`}>
              Check the spelling, try fewer words, or search by the author's name.
            </EmptyState>
          )}
          {!state.searched && !state.loading && (
            <div className="picks">
              <p className="muted">Type a title, upload a cover photo or scan one with your camera — or start with one of these:</p>
              <div className="picks-row">
                {FEATURED.map((f) => (
                  <button type="button" key={f.title} className="pick" onClick={() => searchFromCover(f.title)} aria-label={`Search for ${f.title}`}>
                    <span className="cover"><CoverImage src={f.cover} alt="" /></span>
                    <strong>{f.title}</strong>
                    <span className="author">{f.author}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>

        {!state.error && (
          <div className="book-grid">
            {results.map((b) => (
              <article key={b.key} className={`book-card ${selected?.key === b.key ? 'selected' : ''}`}>
                <button type="button" className="cover cover-btn" onClick={() => setDetails(b)} aria-label={`Details for ${b.title}`}>
                  <CoverImage src={b.cover_url} alt="" />
                </button>
                <h3><button type="button" className="title-btn" onClick={() => setDetails(b)}>{b.title}</button></h3>
                <p className="author">{b.authors.length ? b.authors.join(', ') : <span className="muted">Author not listed</span>}</p>
                <p className="year">{b.first_publish_year ? `First published ${b.first_publish_year}` : 'First published: not listed'}</p>
                <a href={b.source_url} target="_blank" rel="noreferrer">Open Library ↗</a>
                <button type="button" onClick={() => findNearby(b)}>Find nearby</button>
              </article>
            ))}
          </div>
        )}
      </section>

      {details && <BookDetails book={details} onClose={() => setDetails(null)} onFind={() => findNearby(details)} />}
    </>
  )
}
