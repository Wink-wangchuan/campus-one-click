export function receipt(result) {
  return { path: '/applications', query: result?.appNo ? { appNo: result.appNo } : {} }
}

export function fieldError(field, values) {
  const text = String(values[field.key] ?? '').trim()
  if (!text) return field.required ? '请填写' + field.label : ''
  if (field.type === 'number' && !/^[1-9]\d*$/.test(text)) return field.label + '须为正整数'
  if (field.type === 'date') {
    const time = Date.parse(text + 'T00:00:00Z')
    if (!Number.isFinite(time) || new Date(time).toISOString().slice(0, 10) !== text) return '请重新选择' + field.label
    if (field.key === 'end' && values.start && text < values.start) return '结束日期不能早于开始日期'
  }
  if (field.options?.length && !field.options.includes(text)) return '请重新选择' + field.label
  return ''
}

export function formState(fields, values, materials, uploads) {
  const errors = fields.map(field => fieldError(field, values))
  const missing = materials.filter(m => m.required && !uploads[m.label])
  const required = fields.filter(f => f.required).length + materials.filter(m => m.required).length
  const ready = required - missing.length - fields.filter((f, i) => f.required && errors[i]).length
  return { ready, required, first: errors.find(Boolean) || (missing.length ? '请选择材料“' + missing[0].label + '”' : '') }
}
