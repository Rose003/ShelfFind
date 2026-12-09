import { useEffect, useRef, useState } from 'react'
import { detectIsbn, frameCanvas, preprocess, readCover } from '../ocr.js'

const TICK_MS = 1200
const MIN_CONFIDENCE = 55
const MAX_SIDE = 1100 // downscale frames before OCR: faster on phones, still plenty for cover titles

const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, '')

/** Scale the full camera frame down (no cropping) so OCR sees the whole cover. */
function wholeFrame(video) {
  const w = video.videoWidth, h = video.videoHeight
  const k = Math.min(1, MAX_SIDE / Math.max(w, h))
  const c = document.createElement('canvas')
  c.width = Math.round(w * k)
  c.height = Math.round(h * k)
  c.getContext('2d').drawImage(video, 0, 0, c.width, c.height)
  return c
}

/**
 * Live camera scan of the whole cover. Each tick: look for an ISBN barcode (exact), otherwise read all the text
 * on the cover and pick the title (the largest confident lines). A title is only passed on once two consecutive
 * frames agree, so the box doesn't flicker; the person still checks it before searching.
 */
export default function CameraScanner({ onText, onIsbn, onClose }) {
  const videoRef = useRef(null)
  const busy = useRef(false)
  const lastTitle = useRef('')
  const [status, setStatus] = useState('Starting camera…')
  const [found, setFound] = useState(false)
  const [paused, setPaused] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let stream
    let cancelled = false
    ;(async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 1280 } },
          audio: false,
        })
        if (cancelled) return stream.getTracks().forEach((t) => t.stop())
        videoRef.current.srcObject = stream
        await videoRef.current.play()
        setStatus('Point your camera at the book cover, front or back. Hold it steady.')
      } catch (e) {
        setError(
          window.isSecureContext
            ? `Camera unavailable (${e.name}). Allow camera access, or upload a photo instead.`
            : 'The camera needs a secure (https) connection. Upload a photo instead.',
        )
      }
    })()
    return () => {
      cancelled = true
      stream?.getTracks().forEach((t) => t.stop())
    }
  }, [])

  useEffect(() => {
    if (paused || error) return
    const id = setInterval(async () => {
      const video = videoRef.current
      if (busy.current || !video || video.readyState < 2) return
      busy.current = true
      try {
        const isbn = await detectIsbn(frameCanvas(video))
        if (isbn) {
          setStatus(`Barcode found: ISBN ${isbn}`)
          setFound(true)
          setPaused(true)
          onIsbn(isbn)
          return
        }
        const { title, alternatives, confidence } = await readCover(preprocess(wholeFrame(video)))
        if (title.length >= 3 && confidence >= MIN_CONFIDENCE) {
          if (norm(title) === norm(lastTitle.current)) {
            setStatus(`Found the title “${title}”. Check it below, or keep scanning.`)
            setFound(true)
            onText(title, alternatives)
          } else {
            setStatus(`Reading the cover… “${title}”`)
          }
          lastTitle.current = title
        } else {
          setStatus(title ? 'Getting closer… hold the cover steady and well lit.' : 'Looking for text on the cover…')
        }
      } catch {
        setStatus('Text recognition hit a problem. Keep the cover steady and try again.')
      } finally {
        busy.current = false
      }
    }, TICK_MS)
    return () => clearInterval(id)
  }, [paused, error, onText, onIsbn])

  return (
    <div className="scanner">
      {error ? (
        <p className="error">{error}</p>
      ) : (
        <div className={`video-wrap ${found ? 'found' : ''}`}>
          <video ref={videoRef} playsInline muted autoPlay />
          <div className="scan-corners" aria-hidden="true"><span /><span /><span /><span /></div>
          {!paused && <div className="scan-line" aria-hidden="true" />}
        </div>
      )}
      <p className="muted small" aria-live="polite">{status}</p>
      <div className="row">
        {!error && (
          <button type="button" className="secondary" onClick={() => setPaused((p) => !p)}>
            {paused ? 'Resume scanning' : 'Pause'}
          </button>
        )}
        <button type="button" className="link" onClick={onClose}>Stop camera</button>
      </div>
    </div>
  )
}
