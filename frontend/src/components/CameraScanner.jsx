import { useEffect, useRef, useState } from 'react'
import { detectIsbn, frameCanvas, preprocess, recognize } from '../ocr.js'

const TICK_MS = 1500
const MIN_CONFIDENCE = 55

const norm = (s) => s.toLowerCase().replace(/[^a-z0-9]/g, '')

/**
 * Live camera scan. Each tick: try the ISBN barcode first (most reliable), then OCR the guide box.
 * Text is only passed on when it is confident AND identical across two consecutive frames,
 * so the search box doesn't flicker with junk.
 */
export default function CameraScanner({ onText, onIsbn, onClose }) {
  const videoRef = useRef(null)
  const busy = useRef(false)
  const lastText = useRef('')
  const [status, setStatus] = useState('Starting camera…')
  const [frozen, setFrozen] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let stream
    let cancelled = false
    ;(async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        })
        if (cancelled) return stream.getTracks().forEach((t) => t.stop())
        videoRef.current.srcObject = stream
        await videoRef.current.play()
        setStatus('Point the camera at the title, or at the ISBN barcode on the back cover.')
      } catch (e) {
        setError(
          window.isSecureContext
            ? `Camera unavailable (${e.name}). Allow camera access, or upload a photo instead.`
            : 'Camera needs HTTPS (or localhost). Upload a photo instead.',
        )
      }
    })()
    return () => {
      cancelled = true
      stream?.getTracks().forEach((t) => t.stop())
    }
  }, [])

  useEffect(() => {
    if (frozen || error) return
    const id = setInterval(async () => {
      const video = videoRef.current
      if (busy.current || !video || video.readyState < 2) return
      busy.current = true
      try {
        const isbn = await detectIsbn(frameCanvas(video))
        if (isbn) {
          setStatus(`Barcode found: ISBN ${isbn}`)
          setFrozen(true)
          onIsbn(isbn)
          return
        }
        // Guide box: middle 80% width × 40% height.
        const w = video.videoWidth, h = video.videoHeight
        const crop = { x: w * 0.1, y: h * 0.3, w: w * 0.8, h: h * 0.4 }
        const { text, confidence } = await recognize(preprocess(video, crop))
        if (text.length >= 3 && confidence >= MIN_CONFIDENCE) {
          if (norm(text) === norm(lastText.current)) {
            setStatus(`Read “${text}” (confidence ${Math.round(confidence)}%). Pause to edit it below.`)
            onText(text)
          } else {
            setStatus(`Reading… “${text}” (${Math.round(confidence)}%) — hold steady`)
          }
          lastText.current = text
        } else {
          setStatus(text ? `Low confidence (${Math.round(confidence)}%) — move closer or improve lighting` : 'No text yet — fit the title inside the box')
        }
      } catch (e) {
        setStatus('Text recognition hit a problem — keep the cover steady and try again.')
      } finally {
        busy.current = false
      }
    }, TICK_MS)
    return () => clearInterval(id)
  }, [frozen, error, onText, onIsbn])

  return (
    <div className="scanner">
      {error ? (
        <p className="error">{error}</p>
      ) : (
        <div className="video-wrap">
          <video ref={videoRef} playsInline muted />
          <div className="guide" />
        </div>
      )}
      <p className="muted">{status}</p>
      <div className="row">
        {!error && (
          <button type="button" onClick={() => setFrozen((f) => !f)}>
            {frozen ? 'Resume scanning' : 'Pause scanning'}
          </button>
        )}
        <button type="button" className="secondary" onClick={onClose}>Stop camera</button>
      </div>
    </div>
  )
}
