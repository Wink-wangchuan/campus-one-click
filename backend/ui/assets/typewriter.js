// Render cumulative snapshots. The final reply can extend or correct a preview.
const segmenter = typeof Intl.Segmenter === 'function'
  ? new Intl.Segmenter('zh', { granularity: 'grapheme' }) : null

function units(text) {
  const parts = segmenter ? Array.from(segmenter.segment(text), p => p.segment) : Array.from(text)
  const result = []
  for (let i = 0; i < parts.length; i++) {
    let unit = parts[i]
    // Keep amounts, decimal scores, dates, times and percentages intact.
    if (/^[0-9０-９]$/.test(unit)) {
      while (i + 1 < parts.length) {
        if (/^[0-9０-９]$/.test(parts[i + 1])) unit += parts[++i]
        else if (/^[.:：,，/—-]$/.test(parts[i + 1]) && /^[0-9０-９]$/.test(parts[i + 2])) {
          unit += parts[++i] + parts[++i]
        } else break
      }
      if (/^[%％]$/.test(parts[i + 1])) unit += parts[++i]
    }
    result.push(unit)
  }
  return result
}

export function createWriter(render) {
  let target = '', shown = '', queue = [], index = 0
  let frame = null, previous = 0, credit = 0, instant = false
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')

  function cancel() {
    if (frame !== null) cancelAnimationFrame(frame)
    frame = null
  }

  function finish() {
    cancel()
    shown = target
    index = queue.length
    render(shown, false)
  }

  function tick(now) {
    frame = null
    if (reduced.matches || document.hidden) return finish()
    const left = queue.length - index
    credit += Math.min(100, now - previous) * Math.max(1 / 28, left / 1200)
    previous = now
    const count = Math.min(left, Math.floor(credit))
    if (count >= left) return finish()
    frame = requestAnimationFrame(tick)
    if (count) {
      credit -= count
      shown += queue.slice(index, index + count).join('')
      index += count
      render(shown, true)
    }
  }

  function update(value) {
    const text = value ?? ''
    if (text === target) return
    target = text
    if (instant || reduced.matches || document.hidden || !target) return finish()
    if (!target.startsWith(shown)) {
      // Never leave stale streamed content visible after a correction or fallback.
      shown = ''
    }
    queue = units(target.slice(shown.length))
    index = 0
    if (!queue.length) return finish()
    if (frame === null) {
      credit = 0
      previous = performance.now()
      frame = requestAnimationFrame(tick)
    }
    render(shown, true)
  }

  return {
    update,
    skip() { instant = true; finish() },
    cancel
  }
}

// The standalone HTML pages use the same writer without Vue.
export function typeAnswer(element, container) {
  const initial = element.textContent
  const writer = createWriter((value, busy) => {
    if (!element.isConnected) {
      writer.cancel()
      return
    }
    const tail = container && container.scrollHeight - container.scrollTop - container.clientHeight < 54
    element.textContent = value
    element.setAttribute('aria-busy', String(busy))
    if (busy) {
      const cursor = document.createElement('span')
      cursor.setAttribute('aria-hidden', 'true')
      cursor.style.borderRight = '2px solid currentColor'
      cursor.style.marginLeft = '2px'
      element.appendChild(cursor)
    }
    if (tail) container.scrollTop = container.scrollHeight
  })
  writer.update(initial)
  return writer
}
