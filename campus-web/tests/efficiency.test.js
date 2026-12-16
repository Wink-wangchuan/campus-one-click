import test from 'node:test'
import assert from 'node:assert/strict'
import { summarize } from '../src/utils/efficiency.js'

const row = { day: '2026-12-16', demo: 0, total: 3, done: 2, pending: 1, rejected: 0, canceled: 0, samples: 1, seconds: 1800 }
const data = { today: '2026-12-16', rows: [row, { ...row, demo: 1 }, { ...row, day: '2026-12-09' }] }

test('七天按提交日统计，分离演示记录，时长仅计算有时间戳的办结单', () => {
  const r = summarize(data, 7, false)
  assert.deepEqual([r.total, r.other, r.rate, r.average], [3, 3, '66.7%', '30.0 分钟'])
  assert.equal(r.series.length, 7)
  assert.equal(r.series[0].day, '2026-12-10')
  assert.equal(r.series.at(-1).done, 2)
  assert.equal(summarize(data, 30, false).total, 6)
  assert.equal(summarize(data, 30, true).total, 3)
})
test('没有数据时不显示误导性的零耗时或办结率', () => {
  const empty = summarize({ ...data, rows: [] }, 30, false)
  assert.equal(empty.rate, '—')
  assert.equal(empty.average, '—')
})
