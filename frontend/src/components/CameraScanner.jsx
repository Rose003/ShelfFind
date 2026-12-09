import { useEffect, useRef, useState } from 'react'
import { readCoverOrIsbn } from '../ocr.js'

const TICK_MS = 700
const words = (lines) => new Set(lines.flatMap((l) => l.text.toLowerCase().match(/[a-z0-9]{3,}/g) || []))

/**
 * Live camera scan of the whole cover. Each tick: look for an ISBN barcode (exact), otherwise read all the
 * text on the cover. Once two frames in a row agree on most of the words, scanning pauses and the text is
 * handed to the parent, which matches it against Open Library.
 */
export default function CameraScanner({ onRead, onIsbn, onClose }) {
  const videoRef = useRef(null)
  const busy = useRef(false)
  const last = useRef(null)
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
        setStatus('Point your camera at the front cover and hold it steady.')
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
    let stopped = false
    const id = setInterval(async () => {
      const video = videoRef.current
      if (busy.current || !video || video.readyState < 2) return
      busy.current = true
      try {
        const result = await readCoverOrIsbn(video) // the whole frame, scaled down inside
        if (stopped) return
        if (result.isbn) {
          setStatus(`Barcode found: ISBN ${result.isbn}`)
          setFound(true)
          setPaused(true)
          onIsbn(result.isbn)
          return
        }
        const now = words(result.lines)
        if (now.size === 0) {
          setStatus('Looking for text on the cover…')
          last.current = null
          return
        }
        const prev = last.current
        const shared = prev ? [...now].filter((w) => prev.has(w)).length : 0
        last.current = now
        if (prev && shared / Math.max(1, Math.min(now.size, prev.size)) >= 0.6) {
          setStatus('Cover read. Scanning paused: press Resume to scan another book.')
          setFound(true)
          setPaused(true)
          onRead(result)
        } else {
          setStatus(`Reading the cover… ${result.guess ? `“${result.guess}”` : ''}`)
        }
      } catch {
        setStatus('Text recognition hit a problem. Keep the cover steady and try again.')
      } finally {
        busy.current = false
      }
    }, TICK_MS)
    return () => { stopped = true; clearInterval(id) }
  }, [paused, error, onRead, onIsbn])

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
          <button type="button" className="secondary" onClick={() => { last.current = null; setFound(false); setPaused((p) => !p) }}>
            {paused ? 'Resume scanning' : 'Pause'}
          </button>
        )}
        <button type="button" className="link" onClick={onClose}>Stop camera</button>
      </div>
    </div>
  )
}
