import test from 'node:test'
import assert from 'node:assert/strict'
import { ticketEvents, ticketRoute } from '../src/utils/tickets.js'

const events = [
  { new_status: '已受理', note: '工单创建' },
  { new_status: '派单中', note: '由派单中操作' },
  { new_status: '已完工', note: '已更换零件' },
  { old_status: '已完工', new_status: '已完工', note: '学生评价 5 星', created_at: '2026-12-16 12:00' }
]

test('工单链接仅携带单号', () => {
  assert.deepEqual(ticketRoute('BX20261216-0001'), { path: '/tickets', query: { ticketId: 'BX20261216-0001' } })
})
test('进度倒序区分完工和评价，保留真实说明，过滤旧系统自动备注', () => {
  const result = ticketEvents(events, false)
  assert.deepEqual(result.map(e => e.label), ['已评价', '已完工', '派单中', '已受理'])
  assert.deepEqual(result.map(e => e.note), ['学生评价 5 星', '已更换零件', '', ''])
  assert.equal(result[0].time, events[3].created_at)
  assert.equal(events[0].new_status, '已受理')
})
test('演示模式隐藏全部备注，无记录时不推测进度', () => {
  assert.ok(ticketEvents(events, true).every(e => !e.note))
  assert.deepEqual(ticketEvents(undefined, false), [])
})
