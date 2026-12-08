import { createWorker } from 'tesseract.js'
import { BrowserMultiFormatReader } from '@zxing/browser'

// ---------- OCR (Tesseract.js in a web worker; images never leave the browser) ----------
let workerPromise = null
let progressListener = null

function getOcrWorker() {
  if (!workerPromise) {
    const base = `${import.meta.env.BASE_URL}ocr/`
    workerPromise = createWorker('eng', 1, {
      workerPath: `${base}worker.min.js`,
      corePath: base,
      langPath: base,
      gzip: true,
      logger: (m) => progressListener && progressListener(m),
    }).catch((e) => {
      workerPromise = null
      throw e
    })
  }
  return workerPromise
}

/** Grayscale + upscale + contrast stretch. Helps OCR on stylised cover fonts. */
export function preprocess(source, crop) {
  const sw = crop ? crop.w : source.videoWidth || source.naturalWidth || source.width
  const sh = crop ? crop.h : source.videoHeight || source.naturalHeight || source.height
  const sx = crop ? crop.x : 0
  const sy = crop ? crop.y : 0
  const scale = Math.min(2, 1600 / Math.max(sw, sh)) || 1
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(sw * scale)
  canvas.height = Math.round(sh * scale)
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  ctx.drawImage(source, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height)
  const img = ctx.getImageData(0, 0, canvas.width, canvas.height)
  const d = img.data
  let min = 255, max = 0
  for (let i = 0; i < d.length; i += 4) {
    const g = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]
    d[i] = g
    if (g < min) min = g
    if (g > max) max = g
  }
  const range = Math.max(1, max - min)
  for (let i = 0; i < d.length; i += 4) {
    const v = ((d[i] - min) / range) * 255
    d[i] = d[i + 1] = d[i + 2] = v
  }
  ctx.putImageData(img, 0, 0)
  return canvas
}

export function cleanOcrText(text) {
  return text
    .replace(/[^A-Za-z0-9'&:\-\s]/g, ' ')
    .split(/\s+/)
    .filter((w) => w.length > 1 || /^[aAI]$/.test(w))
    .join(' ')
    .trim()
    .slice(0, 120)
}

const titleCase = (s) => (s === s.toUpperCase() ? s.toLowerCase().replace(/\b[a-z]/g, (c) => c.toUpperCase()) : s)

/**
 * Read a cover and guess the title. Covers print the title largest, so the guess is the tallest
 * confident line(s) in reading order. Every other confident line is returned as an alternative.
 * The caller must let the user confirm or edit the guess — OCR is never treated as correct.
 */
export async function readCover(canvas, onProgress) {
  progressListener = onProgress || null
  try {
    const worker = await getOcrWorker()
    const { data } = await worker.recognize(canvas, {}, { text: true, blocks: true })
    const lines = []
    for (const block of data.blocks || []) {
      for (const para of block.paragraphs || []) {
        for (const line of para.lines || []) {
          const text = cleanOcrText(line.text || '')
          if (text.replace(/\s/g, '').length >= 2 && line.confidence >= 45) {
            lines.push({ text, confidence: line.confidence, height: line.bbox.y1 - line.bbox.y0, y: line.bbox.y0 })
          }
        }
      }
    }
    if (!lines.length) return { title: '', alternatives: [], confidence: data.confidence ?? 0 }
    const maxH = Math.max(...lines.map((l) => l.height))
    const titleLines = lines.filter((l) => l.height >= maxH * 0.72).sort((a, b) => a.y - b.y)
    const title = titleCase(titleLines.map((l) => l.text).join(' ')).slice(0, 120)
    const alternatives = [...new Set(lines.filter((l) => !titleLines.includes(l)).sort((a, b) => b.height - a.height).map((l) => titleCase(l.text)))].slice(0, 4)
    const confidence = titleLines.reduce((s, l) => s + l.confidence, 0) / titleLines.length
    return { title, alternatives, confidence }
  } finally {
    progressListener = null
  }
}

/** Quick whole-frame read for the live camera (stability is checked by the caller). */
export async function recognize(canvas) {
  const worker = await getOcrWorker()
  const { data } = await worker.recognize(canvas)
  return { text: titleCase(cleanOcrText(data.text || '')), confidence: data.confidence ?? 0 }
}

// ---------- Barcode / ISBN (native BarcodeDetector where available, ZXing otherwise) ----------
const zxing = new BrowserMultiFormatReader()
let nativeDetector = null
if (typeof window !== 'undefined' && 'BarcodeDetector' in window) {
  try { nativeDetector = new window.BarcodeDetector({ formats: ['ean_13'] }) } catch { nativeDetector = null }
}

export function isIsbn13(code) {
  if (!/^97[89]\d{10}$/.test(code)) return false
  const sum = code.split('').slice(0, 12).reduce((s, c, i) => s + Number(c) * (i % 2 ? 3 : 1), 0)
  return (10 - (sum % 10)) % 10 === Number(code[12])
}

/** Returns an ISBN-13 string or null. Never throws. */
export async function detectIsbn(canvas) {
  try {
    if (nativeDetector) {
      const hit = (await nativeDetector.detect(canvas)).map((c) => c.rawValue).find(isIsbn13)
      if (hit) return hit
    }
  } catch { /* fall through to ZXing */ }
  try {
    const text = zxing.decodeFromCanvas(canvas)?.getText?.()
    return text && isIsbn13(text) ? text : null
  } catch {
    return null
  }
}

export function frameCanvas(source) {
  const w = source.videoWidth || source.naturalWidth || source.width
  const h = source.videoHeight || source.naturalHeight || source.height
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  c.getContext('2d').drawImage(source, 0, 0, w, h)
  return c
}
