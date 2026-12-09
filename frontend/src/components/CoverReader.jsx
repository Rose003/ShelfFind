import { useEffect, useRef, useState } from 'react'
import { detectIsbn, frameCanvas, preprocess, readCover } from '../ocr.js'
import CameraScanner from './CameraScanner.jsx'

const MAX_BYTES = 10 * 1024 * 1024
const TYPES = ['image/jpeg', 'image/png', 'image/webp']

/**
 * Photo / camera → detected title the user must confirm or correct before searching.
 * Barcodes (ISBN) are exact, so those search straight away.
 */
export default function CoverReader({ mode, file, onClose, onSearch, onIsbn }) {
  const [preview, setPreview] = useState(null)
  const [phase, setPhase] = useState('idle') // idle | reading | done | unreadable | invalid | failed
  const [progress, setProgress] = useState(0)
  const [message, setMessage] = useState('')
  const [title, setTitle] = useState('')
  const [alternatives, setAlternatives] = useState([])
  const replaceRef = useRef(null)
  const edited = useRef(false)

  useEffect(() => { if (file) handleFile(file) }, [file]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  async function handleFile(f) {
    setTitle('')
    setAlternatives([])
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
    try {
      const img = new Image()
      img.src = url
      await img.decode()
      const isbn = await detectIsbn(frameCanvas(img))
      if (isbn) {
        setPhase('done')
        setMessage(`Found barcode ISBN ${isbn}. Showing matching records.`)
        onIsbn(isbn)
        return
      }
      const result = await readCover(preprocess(img), (m) => {
        if (m.status === 'recognizing text') setProgress(m.progress)
        else if (m.status?.startsWith('loading')) setMessage('Preparing text recognition…')
      })
      if (!result.title) {
        setPhase('unreadable')
        setMessage("We couldn't read any text on this cover. Try a sharper, well-lit photo taken straight on, or type the title.")
        return
      }
      setTitle(result.title)
      setAlternatives(result.alternatives)
      setPhase('done')
      setMessage(result.confidence < 70
        ? 'We think this is the title, but the photo was hard to read. Please check it.'
        : 'We think this is the title. Check it and correct anything that looks wrong.')
    } catch {
      setPhase('failed')
      setMessage("This image couldn't be processed. It may be damaged or in an unsupported format.")
    }
  }

  const onReplace = (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (f) handleFile(f)
  }

  const submit = (e) => {
    e.preventDefault()
    if (title.trim().length >= 3) onSearch(title.trim())
  }

  return (
    <div className="cover-reader" role="region" aria-label="Find a book from its cover">
      <div className="cr-head">
        <strong>{mode === 'camera' ? 'Scan a cover' : 'Find a book from its cover'}</strong>
        <button type="button" className="link" onClick={onClose}>Close</button>
      </div>

      <div className="cr-body">
        {mode === 'camera' ? (
          <CameraScanner
            onText={(t, alts = []) => { if (edited.current) return; setTitle(t); setAlternatives(alts); setPhase('done'); setMessage('We read the cover. Check the title and correct anything that looks wrong.') }}
            onIsbn={onIsbn}
            onClose={onClose}
          />
        ) : (
          <div className="cr-preview">
            {preview ? <img src={preview} alt="Your cover photo" /> : <div className="cr-placeholder">No photo</div>}
            <label className="button-like secondary small-btn">
              {preview ? 'Replace photo' : 'Choose photo'}
              <input ref={replaceRef} type="file" accept={TYPES.join(',')} onChange={onReplace} hidden />
            </label>
          </div>
        )}

        <form className="cr-form" onSubmit={submit}>
          {phase === 'reading' && (
            <>
              <p className="loading"><span className="spinner" aria-hidden="true" />{message}</p>
              <progress value={progress} max="1" aria-label="Text recognition progress" />
            </>
          )}
          {['invalid', 'unreadable', 'failed'].includes(phase) && <p className="error">{message}</p>}
          {(phase === 'done' || title) && (
            <>
              {phase === 'done' && <p className="muted small">{message}</p>}
              <label htmlFor="detected-title">Book title</label>
              <input id="detected-title" value={title} onChange={(e) => { edited.current = true; setTitle(e.target.value) }} placeholder="Type or correct the title" />
              {alternatives.length > 0 && (
                <div className="chips" aria-label="Other text found on the cover">
                  <span className="muted small">Other text found:</span>
                  {alternatives.map((a) => (
                    <button type="button" key={a} className="chip" onClick={() => { edited.current = true; setTitle(a) }}>{a}</button>
                  ))}
                </div>
              )}
              <button type="submit" disabled={title.trim().length < 3}>Search this title</button>
            </>
          )}
          {phase === 'idle' && mode !== 'camera' && <p className="muted small">Choose a clear photo of the front cover.</p>}
        </form>
      </div>
    </div>
  )
}
