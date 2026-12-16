export function summarize(data, days, demo) {
  const end = Date.parse(data.today + 'T00:00:00Z')
  const series = Array.from({ length: days }, (_, i) => ({
    day: new Date(end - (days - 1 - i) * 86400000).toISOString().slice(0, 10), total: 0, done: 0
  }))
  const dates = new Map(series.map(day => [day.day, day]))
  const totals = { total: 0, done: 0, pending: 0, rejected: 0, canceled: 0, samples: 0, seconds: 0 }
  let other = 0
  for (const row of data.rows) {
    const day = dates.get(row.day)
    if (!day) continue
    if (Boolean(row.demo) !== demo) {
      other += row.total
      continue
    }
    day.total = row.total
    day.done = row.done
    for (const key of Object.keys(totals)) totals[key] += row[key]
  }
  return { ...totals, series, other, peak: Math.max(1, ...series.map(d => d.total)),
    rate: totals.total ? (totals.done * 100 / totals.total).toFixed(1) + '%' : '—',
    average: totals.samples ? duration(totals.seconds / totals.samples) : '—' }
}

function duration(seconds) {
  if (seconds < 60) return Math.round(seconds) + ' 秒'
  if (seconds < 3600) return (seconds / 60).toFixed(1) + ' 分钟'
  return (seconds / 3600).toFixed(1) + ' 小时'
}
