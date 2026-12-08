// Self-host the OCR engine so it works on networks that block CDNs (copied into public/ocr/ before dev/build).
import { copyFileSync, mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const out = new URL('../public/ocr/', import.meta.url).pathname
mkdirSync(out, { recursive: true })
const tjs = dirname(require.resolve('tesseract.js/package.json'))
const core = dirname(require.resolve('tesseract.js-core/package.json'))
const eng = dirname(require.resolve('@tesseract.js-data/eng/package.json'))

copyFileSync(join(tjs, 'dist/worker.min.js'), join(out, 'worker.min.js'))
for (const f of ['tesseract-core-lstm.wasm.js', 'tesseract-core-simd-lstm.wasm.js', 'tesseract-core-relaxedsimd-lstm.wasm.js']) {
  copyFileSync(join(core, f), join(out, f))
}
copyFileSync(join(eng, '4.0.0_best_int/eng.traineddata.gz'), join(out, 'eng.traineddata.gz'))
console.log('OCR assets copied to public/ocr/')
