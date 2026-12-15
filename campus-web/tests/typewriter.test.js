import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

// The standalone browser script lives outside the Vue package's ESM scope.
const source = await readFile(new URL('../../backend/ui/assets/typewriter.js', import.meta.url))
const { createWriter } = await import('data:text/javascript;base64,' + source.toString('base64'))

function setup() {
  const frames = new Map()
  const log = []
  const media = { matches: false }
  let now = performance.now(), id = 0
  globalThis.window = { matchMedia: () => media }
  globalThis.document = { hidden: false }
  globalThis.requestAnimationFrame = callback => {
    frames.set(++id, callback)
    return id
  }
  globalThis.cancelAnimationFrame = key => frames.delete(key)
  const writer = createWriter((text, busy) => log.push({ text, busy }))
  function tick() {
    now += 30
    for (const [key, fn] of [...frames]) {
      frames.delete(key)
      fn(now)
    }
  }
  function drain() {
    for (let i = 0; frames.size && i < 400; i++) tick()
    assert.equal(frames.size, 0)
  }
  return { writer, log, media, tick, drain }
}

test('分段续写不重播，金额、百分比与组合表情完整显示', () => {
  const { writer, log, tick, drain } = setup()
  const part = '前 12.5%，金额 2350 元。'
  writer.update(part)
  tick()
  tick()
  const full = part + '补充 👩‍💻。'
  writer.update(full)
  drain()
  let last = ''
  for (const { text } of log) {
    assert.ok(text.startsWith(last) && full.startsWith(text))
    assert.doesNotMatch(text, /(?:1|12|12\.|12\.5|2|23|235|👩|👩‍)$/u)
    last = text
  }
  assert.deepEqual(log.at(-1), { text: full, busy: false })
})

test('最终结果纠正预览，跳过动画后不再有延迟更新', () => {
  const { writer, log, tick, drain } = setup()
  writer.update('预览内容')
  tick()
  writer.update('最终内容')
  assert.equal(log.at(-1).text, '')
  writer.skip()
  const count = log.length
  drain()
  assert.equal(log.length, count)
  assert.deepEqual(log.at(-1), { text: '最终内容', busy: false })
})

test('取消输出清除待执行帧，减少动态效果及后台标签页直接显示', () => {
  const { writer, log, media, drain } = setup()
  writer.update('未完成的文字')
  writer.cancel()
  const count = log.length
  drain()
  assert.equal(log.length, count)
  media.matches = true
  writer.update('减少动态效果')
  assert.deepEqual(log.at(-1), { text: '减少动态效果', busy: false })
  media.matches = false
  document.hidden = true
  writer.update('后台标签页')
  assert.deepEqual(log.at(-1), { text: '后台标签页', busy: false })
})
