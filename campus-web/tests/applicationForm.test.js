import test from 'node:test'
import assert from 'node:assert/strict'
import { fieldError, formState, receipt } from '../src/utils/applicationForm.js'

const copies = { key: 'copies', type: 'number', label: '份数', required: true }
const end = { key: 'end', type: 'date', label: '结束日期', required: true }

test('必填数量只接受正整数', () => {
  for (const value of ['', ' ', 0, '-2', '1.5', '1e2']) assert.ok(fieldError(copies, { copies: value }))
  assert.equal(fieldError(copies, { copies: 2 }), '')
})
test('日期必须存在，允许同一天请假', () => {
  assert.ok(fieldError(end, { end: '2026-02-29' }))
  assert.ok(fieldError(end, { start: '2026-12-18', end: '2026-12-17' }))
  assert.equal(fieldError(end, { start: '2026-12-18', end: '2026-12-18' }), '')
})
test('材料计数排除选填项，补交可保留原件', () => {
  const docs = [{ label: '证明', required: true }, { label: '备注' }]
  assert.deepEqual(formState([copies], { copies: '1' }, docs, {}), { required: 2, ready: 1, first: '请选择材料“证明”' })
  assert.deepEqual(formState([copies], { copies: '1' }, docs, { 证明: { path: 'saved' } }), { required: 2, ready: 2, first: '' })
})
test('申请回执链接只带单号', () => {
  assert.deepEqual(receipt({ appNo: 'SQ-1', form: { name: 'sample' } }), { path: '/applications', query: { appNo: 'SQ-1' } })
  assert.deepEqual(receipt().query, {})
})
