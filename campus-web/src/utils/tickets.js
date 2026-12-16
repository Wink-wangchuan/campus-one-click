export function ticketRoute(ticketId) {
  return { path: '/tickets', query: { ticketId } }
}

export function ticketEvents(events, presenting) {
  return (events || []).map(event => {
    const rating = event.old_status === '已完工' && event.new_status === '已完工'
    const note = event.note?.trim()
    return {
      label: rating ? '已评价' : event.new_status,
      time: event.created_at,
      note: presenting || !note || note === '工单创建' || note === '由' + event.new_status + '操作' ? '' : note
    }
  }).reverse()
}
