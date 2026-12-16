import request from '@/utils/request'

// ---------- 认证 ----------
export const login = (data) => request.post('/auth/login', data)
export const register = (data) => request.post('/auth/register', data)
export const forgot = (data) => request.post('/auth/forgot', data)
export const me = () => request.get('/auth/me')
export const changePassword = (data) => request.post('/auth/password', data)
export const logout = () => request.post('/auth/logout')

// ---------- 个人中心 ----------
export const uploadAvatar = (data) => request.post('/profile/avatar', data)
export const removeAvatar = () => request.delete('/profile/avatar')

// ---------- 总览 ----------
export const getStats = () => request.get('/stats')
export const health = () => request.get('/health')

// ---------- 办事大厅 ----------
export const listServices = (params) => request.get('/services', { params })
export const matchServices = (q) => request.get('/services/match', { params: { q } })
export const getService = (code) => request.get(`/services/${code}`)

// ---------- 事项申请 ----------
export const listApplications = (params) => request.get('/applications', { params })
export const getApplication = (appNo) => request.get(`/applications/${appNo}`)
export const createApplication = (data) => request.post('/applications', data)
export const applicationAction = (appNo, data) =>
  request.post(`/applications/${appNo}/action`, data)

// ---------- 管理员 ----------
export const getRoles = () => request.get('/admin/roles')
export const listUsers = (params) => request.get('/admin/users', { params })
export const approveUser = (username, role) =>
  request.post(`/admin/users/${username}/approve`, { role })
export const changeUserRole = (username, role) =>
  request.post(`/admin/users/${username}/role`, { role })
export const rejectUser = (username, reason) =>
  request.post(`/admin/users/${username}/reject`, { reason })
export const listRequests = () => request.get('/admin/requests')
export const resolveRequest = (id, action) =>
  request.post(`/admin/requests/${id}/resolve`, { action })
export const loginEvents = (limit = 30) =>
  request.get('/admin/login-events', { params: { limit } })

// ---------- AI 引擎（经 Java 代理） ----------
export const aiHealth = () => request.get('/ai/health')
export const aiChat = (data, signal) => request.post('/ai/chat', data, { signal, timeout: 260000 })
export const answerFeedback = data => request.post('/ai/feedback', data)
export const getPilot = () => request.get('/ai/pilot')
export const aiUpload = (data, signal) => request.post('/ai/upload', data, { signal })
export const kbDocs = () => request.get('/ai/kb/docs')
export const kbSearch = (params) => request.get('/ai/kb/search', { params })
export const getTraces = (limit = 50) => request.get('/ai/traces', { params: { limit } })
export const getMetrics = () => request.get('/ai/metrics')
export const getEvalRuns = () => request.get('/ai/eval/runs')
export const runEval = (limit = 20) => request.post('/ai/eval', { limit })

// ---------- 拍照报修 / 工单 / 资格判定 ----------
export const aiCreateTicket = (data) => request.post('/ai/tickets', data)
export const aiTickets = (params) => request.get('/ai/tickets', { params })
export const aiTicket = (ticketId, signal) =>
  request.get(`/ai/tickets/${encodeURIComponent(ticketId)}`, { silent: true, signal })
export const aiTicketStatus = (ticketId, data) =>
  request.post(`/ai/tickets/${ticketId}/status`, data)
export const aiTicketRate = (ticketId, data) =>
  request.post(`/ai/tickets/${ticketId}/rate`, data)
export const aiDecision = (data) => request.post('/ai/decision', data)
export const aiPolicies = () => request.get('/ai/policies')
export const aiUploadBlob = (filename) =>
  request.get(`/ai/uploads/${encodeURIComponent(filename)}`, { responseType: 'blob', silent: true })

// 材料照片需要带 JWT 取回，转成浏览器可直接展示的 blob 地址
export const fetchUploadBlob = (imageUrl) =>
  request.get(imageUrl.replace(/^\/api/, ''), { responseType: 'blob' })

export const chatProgress = (id, signal) =>
  request.get('/ai/chat/progress', { params: { request_id: id }, signal, silent: true, timeout: 3500 })
export const clearChat = (id) => request.post('/ai/chat/reset', { conversation_id: id }, { silent: true })
export const reviewMaterial = (data, signal) =>
  request.post('/ai/upload', { ...data, preview_only: true, purpose: 'material' }, { signal, timeout: 115000 })
export const runRegression = () => request.post('/ai/eval', { suite: 'regression' })

export const resubmitApplication = (id, data) => request.post('/applications/' + encodeURIComponent(id) + '/resubmit', data)
export const saveDraft = data => request.post('/drafts', data)
export const listDrafts = serviceCode => request.get('/drafts', { params: { serviceCode } })
export const expiringDrafts = () => request.get('/drafts/expiring', { silent: true })
export const getEfficiency = () => request.get('/admin/efficiency', { silent: true })
export const deleteDraft = data => request.post('/drafts/remove', data)
export const chatConditions = data => request.post('/ai/chat/conditions', data)
