import { createWorker } from 'tesseract.js'
import { BrowserMultiFormatReader } from '@zxing/browser'
import { BarcodeFormat, DecodeHintType } from '@zxing/library'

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
    }).then(async (worker) => {
      // Automatic page layout: covers have several separate text blocks (title, author, blurbs).
      await worker.setParameters({ tessedit_pageseg_mode: '3' })
      return worker
    }).catch((e) => {
      workerPromise = null
      throw e
    })
  }
  return workerPromise
}

/** Start loading the OCR engine early (when the person opens Upload or Scan), so reading starts at once. */
export function preloadOcr() {
  getOcrWorker().catch(() => {})
}

const OCR_MAX_SIDE = 1000 // measured: ~2x faster than 1600px with the same accuracy on cover text

/**
 * Grayscale + contrast stretch, downscaled so the longest side is at most 1000px.
 * mode: 'otsu' (global black/white), 'light' (local threshold: pale text on a busy or mid-tone background),
 * 'dark' (local threshold: dark text). The local modes rescue covers a single threshold can't read.
 */
export function preprocess(source, crop, mode = 'otsu') {
  const sw = crop ? crop.w : source.videoWidth || source.naturalWidth || source.width
  const sh = crop ? crop.h : source.videoHeight || source.naturalHeight || source.height
  const sx = crop ? crop.x : 0
  const sy = crop ? crop.y : 0
  const scale = Math.min(1.5, OCR_MAX_SIDE / Math.max(sw, sh)) || 1
  const canvas = document.createElement('canvas')
  const W = (canvas.width = Math.round(sw * scale))
  const H = (canvas.height = Math.round(sh * scale))
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  ctx.drawImage(source, sx, sy, sw, sh, 0, 0, W, H)
  const img = ctx.getImageData(0, 0, W, H)
  const d = img.data
  const g = new Float32Array(W * H)
  let min = 255, max = 0
  for (let i = 0, j = 0; i < d.length; i += 4, j++) {
    const v = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]
    g[j] = v
    if (v < min) min = v
    if (v > max) max = v
  }
  const range = Math.max(1, max - min)
  for (let j = 0; j < g.length; j++) g[j] = ((g[j] - min) / range) * 255

  const out = new Uint8ClampedArray(W * H)
  if (mode === 'light' || mode === 'dark') {
    // Compare each pixel with the mean of its neighbourhood (integral image, O(1) per pixel).
    const I = new Float64Array((W + 1) * (H + 1))
    for (let y = 0; y < H; y++) {
      let row = 0
      for (let x = 0; x < W; x++) { row += g[y * W + x]; I[(y + 1) * (W + 1) + x + 1] = I[y * (W + 1) + x + 1] + row }
    }
    const R = Math.max(8, Math.round(Math.min(W, H) / 24))
    for (let y = 0; y < H; y++) {
      const y0 = Math.max(0, y - R), y1 = Math.min(H, y + R + 1)
      for (let x = 0; x < W; x++) {
        const x0 = Math.max(0, x - R), x1 = Math.min(W, x + R + 1)
        const mean = (I[y1 * (W + 1) + x1] - I[y0 * (W + 1) + x1] - I[y1 * (W + 1) + x0] + I[y0 * (W + 1) + x0]) / ((x1 - x0) * (y1 - y0))
        const v = g[y * W + x]
        out[y * W + x] = (mode === 'light' ? v > mean + 18 : v < mean - 18) ? 0 : 255
      }
    }
  } else {
    const hist = new Array(256).fill(0)
    for (let j = 0; j < g.length; j++) hist[g[j] | 0]++
    let sum = 0
    for (let t = 0; t < 256; t++) sum += t * hist[t]
    let sB = 0, wB = 0, best = -1, thr = 128
    for (let t = 0; t < 256; t++) {
      wB += hist[t]
      if (!wB) continue
      const wF = g.length - wB
      if (!wF) break
      sB += t * hist[t]
      const between = wB * wF * (sB / wB - (sum - sB) / wF) ** 2
      if (between > best) { best = between; thr = t }
    }
    for (let j = 0; j < g.length; j++) out[j] = g[j] > thr ? 255 : 0
  }
  for (let i = 0, j = 0; i < d.length; i += 4, j++) d[i] = d[i + 1] = d[i + 2] = out[j]
  ctx.putImageData(img, 0, 0)
  return canvas
}

export function cleanOcrText(text) {
  return text
    .replace(/[^A-Za-z0-9\u00C0-\u024F'&:,\-\s]/g, ' ')
    .split(/\s+/)
    .filter((w) => w.length > 1 || /^[aAI]$/.test(w))
    .join(' ')
    .replace(/[,:\-]+$/, '')
    .trim()
    .slice(0, 120)
}

export const titleCase = (s) => (s === s.toUpperCase() ? s.toLowerCase().replace(/(^|[\s'-])([a-z\u00e0-\u024f])/g, (m) => m.toUpperCase()) : s)

const letters = (s) => s.replace(/[^A-Za-z\u00C0-\u024F]/g, '').length

async function readLines(worker, canvas) {
  const { data } = await worker.recognize(canvas, {}, { text: true, blocks: true })
  const lines = []
  for (const block of data.blocks || []) {
    for (const para of block.paragraphs || []) {
      for (const line of para.lines || []) {
        const text = cleanOcrText(line.text || '')
        if (letters(text) >= 2 && line.confidence >= 40) {
          lines.push({ text, confidence: Math.round(line.confidence), height: line.bbox.y1 - line.bbox.y0, y: line.bbox.y0 })
        }
      }
    }
  }
  return lines
}

const useful = (lines) => lines.filter((l) => letters(l.text) >= 3 && l.confidence >= 60).length

/**
 * Read every line of text on a cover (title, author, anything else), with its size and position.
 * A plain black/white pass first; if that finds little, local-threshold passes for pale or dark text.
 * We don't decide which line is the title here: the server matches all of them against Open Library.
 * `guess` (the tallest line) is only a fallback for the editable title box.
 */
export async function readCover(source, onProgress) {
  progressListener = onProgress || null
  try {
    const worker = await getOcrWorker()
    let lines = await readLines(worker, preprocess(source, null, 'otsu'))
    for (const mode of ['light', 'dark']) {
      if (useful(lines) >= 2) break
      const more = await readLines(worker, preprocess(source, null, mode))
      const seen = new Set(lines.map((l) => l.text.toLowerCase()))
      lines = lines.concat(more.filter((l) => !seen.has(l.text.toLowerCase())))
    }
    lines.sort((a, b) => a.y - b.y)
    const tallest = lines.reduce((m, l) => (l && (!m || l.height > m.height) ? l : m), null)
    return {
      lines,
      guess: tallest ? titleCase(tallest.text) : '',
      others: [...new Set(lines.filter((l) => l !== tallest).map((l) => titleCase(l.text)))].slice(0, 4),
    }
  } finally {
    progressListener = null
  }
}

/**
 * Barcode and text together: OCR starts first (it runs in its worker), and the barcode check runs on this
 * thread meanwhile. Returns { isbn } when a book barcode is found, otherwise the readCover() result.
 */
export async function readCoverOrIsbn(source, onProgress) {
  const ocr = readCover(source, onProgress)
  ocr.catch(() => {})
  await new Promise((r) => setTimeout(r, 0)) // let the OCR request reach the worker before the barcode scan
  const isbn = await detectIsbn(frameCanvas(source))
  if (isbn) return { isbn }
  return ocr
}

// ---------- Barcode / ISBN (native BarcodeDetector where available, ZXing otherwise) ----------
// Book barcodes are EAN-13; looking only for that format is several times faster than trying every format.
const zxing = new BrowserMultiFormatReader(new Map([[DecodeHintType.POSSIBLE_FORMATS, [BarcodeFormat.EAN_13]]]))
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

/** Copy of an image or video frame for barcode reading, at most 1600px on its longest side (phone photos are 12MP+). */
export function frameCanvas(source, maxSide = 1600) {
  const sw = source.videoWidth || source.naturalWidth || source.width
  const sh = source.videoHeight || source.naturalHeight || source.height
  const k = Math.min(1, maxSide / Math.max(sw, sh))
  const w = Math.round(sw * k)
  const h = Math.round(sh * k)
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  c.getContext('2d').drawImage(source, 0, 0, w, h)
  return c
}
