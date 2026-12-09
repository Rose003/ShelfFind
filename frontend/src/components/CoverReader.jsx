import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { readCoverOrIsbn } from '../ocr.js'
import CameraScanner from './CameraScanner.jsx'
import { CoverImage } from './ui.jsx'

const MAX_BYTES = 10 * 1024 * 1024
const TYPES = ['image/jpeg', 'image/png', 'image/webp']

const byline = (b) => [b.authors?.slice(0, 2).join(', '), b.first_publish_year].filter(Boolean).join(' · ')

/**
 * Photo / camera → every line of text on the cover → matched against Open Library on the server →
 * "Is this your book?" for the reader to confirm. If nothing matches, the text we read is offered
 * as an editable title. Barcodes (ISBN) are exact, so those search straight away.
 */
export default function CoverReader({ mode, file, onClose, onSearch, onIsbn, outage }) {
  const [preview, setPreview] = useState(null)
  // idle | reading | matching | matched | nomatch | unreadable | invalid | failed
  const [phase, setPhase] = useState('idle')
  const [progress, setProgress] = useState(0)
  const [message, setMessage] = useState('')
  const [title, setTitle] = useState('')
  const [readText, setReadText] = useState([])
  const [match, setMatch] = useState(null) // { candidates, confidence }
  const [showOthers, setShowOthers] = useState(false)
  const [scanKey, setScanKey] = useState(0)
  const reqRef = useRef(null)

  useEffect(() => { if (file) handleFile(file) }, [file]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])
  useEffect(() => () => reqRef.current?.abort(), [])

  const identify = useCallback(async (result) => {
    setTitle(result.guess)
    setReadText(result.others)
    setShowOthers(false)
    if (!result.lines.length) {
      setPhase('unreadable')
      setMessage("We couldn't read any text on this cover. Try a sharper, well-lit photo taken straight on, or type the title.")
      return
    }
    setPhase('matching')
    setMessage('Matching the cover with Open Library…')
    reqRef.current?.abort()
    const ac = (reqRef.current = new AbortController())
    try {
      const data = await api.identifyCover(result.lines.map(({ text, height, y }) => ({ text, height, y })), outage, ac.signal)
      if (data.candidates?.length) {
        const t = data.candidates[0].title
        setTitle(t)
        // Don't offer bits of the matched title back as "other text".
        setReadText((r) => r.filter((x) => !t.toLowerCase().includes(x.toLowerCase())))
        setMatch(data)
        setPhase('matched')
      } else {
        setPhase('nomatch')
        setMessage("We read the cover but couldn't match it to a book in Open Library. Check the title below and search.")
      }
    } catch (e) {
      if (e.name === 'AbortError') return
      setPhase('nomatch')
      setMessage(`${e.message} You can still search with the title we read.`)
    }
  }, [outage])

  async function handleFile(f) {
    setTitle('')
    setReadText([])
    setMatch(null)
    if (!TYPES.includes(f.type)) {
      setPreview(null)
      setPhase('invalid')
      setMessage('Please choose a JPG, PNG or WebP photo.')
      return
    }
    if (f.size > MAX_BYTES) {
      setPreview(null)
      setPhase('invalid')
      setMessage('That photo is larger than 10 MB. Please choose a smaller one.')
      return
    }
    const url = URL.createObjectURL(f)
    setPreview(url)
    setPhase('reading')
    setProgress(0)
    setMessage('Reading the cover…')
    let result
    try {
      const img = new Image()
      img.src = url
      await img.decode()
      result = await readCoverOrIsbn(img, (m) => {
        if (m.status === 'recognizing text') { setProgress(m.progress); setMessage('Reading the cover…') }
        else if (m.status?.startsWith('loading')) setMessage('Preparing text recognition…')
      })
      if (result.isbn) {
        setPhase('idle')
        setMessage('')
        onIsbn(result.isbn)
        return
      }
    } catch {
      setPhase('failed')
      setMessage("This image couldn't be processed. It may be damaged or in an unsupported format.")
      return
    }
    identify(result)
  }

  const onCameraRead = useCallback((result) => identify(result), [identify])

  const onReplace = (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (f) handleFile(f)
  }

  const choose = (b) => onSearch(`${b.title} ${b.authors?.[0] || ''}`.trim())
  const submit = (e) => {
    e.preventDefault()
    if (title.trim().length >= 3) onSearch(title.trim())
  }
  const scanAgain = () => { setPhase('idle'); setMatch(null); setScanKey((k) => k + 1) }

  const top = match?.candidates?.[0]
  const others = match?.candidates?.slice(1) || []
  const showForm = ['matched', 'nomatch', 'unreadable'].includes(phase)

  return (
    <div className="cover-reader" role="region" aria-label="Find a book from its cover">
      <div className="cr-head">
        <strong>{mode === 'camera' ? 'Scan a cover' : 'Find a book from its cover'}</strong>
        <button type="button" className="link" onClick={onClose}>Close</button>
      </div>

      <div className="cr-body">
        {mode === 'camera' ? (
          <CameraScanner key={scanKey} onRead={onCameraRead} onIsbn={onIsbn} onClose={onClose} />
        ) : (
          <div className="cr-preview">
            {preview ? <img src={preview} alt="Your cover photo" /> : <div className="cr-placeholder">No photo</div>}
            <label className="button-like secondary small-btn">
              {preview ? 'Replace photo' : 'Choose photo'}
              <input type="file" accept={TYPES.join(',')} onChange={onReplace} hidden />
            </label>
          </div>
        )}

        <div className="cr-form">
          {(phase === 'reading' || phase === 'matching') && (
            <>
              <p className="loading"><span className="spinner" aria-hidden="true" />{message}</p>
              {phase === 'reading' && <progress value={progress} max="1" aria-label="Text recognition progress" />}
            </>
          )}
          {['invalid', 'failed'].includes(phase) && <p className="error">{message}</p>}

          {phase === 'matched' && top && (
            <div className="cr-match" aria-live="polite">
              <p className="cr-q">Is this your book?</p>
              <div className="cr-candidate">
                <CoverImage src={top.cover_url} alt={`Cover of ${top.title}`} className="cr-thumb" />
                <div>
                  <strong>{top.title}</strong>
                  <div className="muted small">{byline(top)}</div>
                  {match.confidence !== 'high' && <div className="muted small">Possible match. Please check it's the right book.</div>}
                  <div className="row">
                    <button type="button" onClick={() => choose(top)}>Yes, this one</button>
                    {others.length > 0 && !showOthers && (
                      <button type="button" className="secondary" onClick={() => setShowOthers(true)}>No, show others</button>
                    )}
                    {mode === 'camera' && <button type="button" className="link" onClick={scanAgain}>Scan again</button>}
                  </div>
                </div>
              </div>
              {showOthers && (
                <ul className="cr-others" aria-label="Other possible matches">
                  {others.map((b) => (
                    <li key={b.key}>
                      <button type="button" className="cr-other" onClick={() => choose(b)}>
                        <CoverImage src={b.cover_url} alt="" className="cr-mini" label="" />
                        <span><strong>{b.title}</strong><span className="muted small">{byline(b)}</span></span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {['nomatch', 'unreadable'].includes(phase) && <p className={phase === 'unreadable' ? 'error' : 'muted small'}>{message}</p>}

          {showForm && (
            <form onSubmit={submit} className="cr-manual">
              <label htmlFor="detected-title">{phase === 'matched' ? 'Not listed? Type or correct the title' : 'Book title'}</label>
              <div className="row">
                <input id="detected-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Type or correct the title" />
                <button type="submit" className={phase === 'matched' ? 'secondary' : ''} disabled={title.trim().length < 3}>Search</button>
              </div>
              {readText.length > 0 && (
                <div className="chips" aria-label="Other text found on the cover">
                  <span className="muted small">Also on the cover:</span>
                  {readText.map((a) => (
                    <button type="button" key={a} className="chip" onClick={() => setTitle(a)}>{a}</button>
                  ))}
                </div>
              )}
              {mode === 'camera' && phase !== 'matched' && <button type="button" className="link" onClick={scanAgain}>Scan again</button>}
            </form>
          )}
          {phase === 'idle' && mode !== 'camera' && <p className="muted small">Choose a clear photo of the front cover.</p>}
        </div>
      </div>
    </div>
  )
}
