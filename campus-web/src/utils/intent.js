import { routeLabRequest } from './labwise'

export function askCampus(user, router, text) {
  const q = text.trim()
  if (!q) return
  if (routeLabRequest(q) === 'open') return
  user.transfer = { question: q }
  router.push('/chat')
}

export function formHints(service, q) {
  const draft = {}
  for (const f of service.fields || []) {
    if (!['purpose', 'language', 'award'].includes(f.key) || !f.options?.length) continue
    const hits = f.options.filter(v => q.includes(v))
    if (hits.length === 1 && !/不要|不想|不是|不办/.test(q)) draft[f.key] = hits[0]
  }
  const count = q.match(/([1-9]|[一二两三四五六七八九])份/)
  if (count && service.fields?.some(f => f.key === 'copies') && !/免费|多少|几份|不要/.test(q)) {
    draft.copies = String(Number(count[1]) || ('一二三四五六七八九'.indexOf(count[1].replace('两', '二')) + 1))
  }
  return draft
}
export function isQuestion(q) {
  return /吗|呢|能否|[?？]|多少|多久|怎么|如何|什么|条件|资格|哪些|排名|综测|平均|前\s*\d+%|能申请|需要|流程|为什么/.test(q)
}
