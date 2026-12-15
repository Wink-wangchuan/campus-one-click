import test from 'node:test'
import assert from 'node:assert/strict'
import { labIntent, labLink } from '../src/utils/labwise.js'

test('明确预约和系统导航直接进入 LabWise', () => {
  for (const text of [
    '你好，我想预约机房', '在吗？我想预约机房', '我想预约机房', '帮我约个机房', '我要预约明天下午的实验室', '实验室机房预约',
    '机房预约', '我想预订一间实训室', '上机预约', '我要借机房', '预约计算机教室',
    '帮我打开 LabWise！', '去预约电脑室', '我想订机房', '预约一下明天的微机室'
  ]) assert.equal(labIntent(text), 'open', text)
  assert.equal(labLink.href, 'https://lab.nebulark.me/')
})

test('预约咨询、故障反馈和订单管理不自动跳转', () => {
  for (const text of [
    '你好！机房怎么预约？', '在吗？机房可以约吗', '机房怎么预约？', '如何预约实验室', '机房怎么约', '预约机房需要提前几天',
    '实验室预约有规定吗', '机房预约入口在哪里', '取消机房预约', '预约机房失败了',
    '我已经预约了机房', 'LabWise 打不开', '能预约机房吗', '机房可以约吗'
  ]) assert.equal(labIntent(text), 'guide', text)
})

test('否定、报修和普通场地仍走原流程', () => {
  for (const text of [
    '在吗？我不想预约机房', '我不想预约机房', '别帮我打开 LabWise', '不预约机房', '我要预约教室',
    '场地预约', '我想预约会议室', '机房电脑坏了帮我报修', '实验室漏水了',
    '我要在机房预约图书馆座位', '预约机房旁的教室', '我想预约上机考试',
    '机房开放时间', '帮我开在读证明', '我要去实验室拿成绩单'
  ]) assert.equal(labIntent(text), null, text)
})

test('省略对象的追问只在上一条是 LabWise 时生效', () => {
  for (const text of ['帮我打开', '去预约', '那就帮我打开', '打开系统']) {
    assert.equal(labIntent(text, 'guide'), 'open', text)
    assert.equal(labIntent(text), null, text)
  }
  assert.equal(labIntent('我不想预约了', 'guide'), null)
  assert.equal(labIntent('我要预约教室', 'open'), null)
})
