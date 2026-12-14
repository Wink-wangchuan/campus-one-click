// PDF 只在浏览器内解码。仅将用户确认过的单页画布提交预审。
export async function renderPage(file, number) {
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d', { alpha: false })
  let pages = 1
  if (file.type === 'application/pdf' || /\.pdf$/i.test(file.name)) {
    const pdf = await import('pdfjs-dist')
    const worker = await import('pdfjs-dist/build/pdf.worker.min.mjs?url')
    pdf.GlobalWorkerOptions.workerSrc = worker.default
    const job = pdf.getDocument({ data: await file.arrayBuffer(), isEvalSupported: false, maxImageSize: 24000000 })
    try {
      const doc = await job.promise
      pages = doc.numPages
      const page = await doc.getPage(number)
      const base = page.getViewport({ scale: 1 })
      const viewport = page.getViewport({ scale: Math.min(3, 1900 / Math.max(base.width, base.height)) })
      canvas.width = Math.ceil(viewport.width)
      canvas.height = Math.ceil(viewport.height)
      await page.render({ canvasContext: ctx, viewport }).promise
    } finally { await job.destroy() }
  } else {
    const image = await createImageBitmap(file)
    try {
      const scale = Math.min(1, 1900 / Math.max(image.width, image.height))
      canvas.width = Math.max(1, Math.round(image.width * scale))
      canvas.height = Math.max(1, Math.round(image.height * scale))
      ctx.fillStyle = 'white'
      ctx.fillRect(0, 0, canvas.width, canvas.height)
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height)
    } finally { image.close() }
  }
  return { canvas, pages }
}

export function quality(canvas) {
  const { width, height } = canvas
  if (Math.min(width, height) < 300) return '分辨率偏低，建议换用清晰原图。'
  const pixels = canvas.getContext('2d').getImageData(0, 0, width, height).data
  let contrast = 0, dark = 0
  for (let i = 4; i < pixels.length; i += 20) {
    contrast += Math.abs(pixels[i] - pixels[i - 4])
    dark += pixels[i] < 40 ? 1 : 0
  }
  if (dark * 20 > pixels.length * 0.8) return '画面偏暗，请检查文字和印章。'
  if (contrast * 20 < pixels.length * 0.9) return '清晰度可能不足，请检查模糊、反光和空白区域。'
  return ''
}
