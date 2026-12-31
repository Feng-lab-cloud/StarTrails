// 星轨 · 前端 API 客户端（所有请求走同源 /api，无外部网络）
const BASE = '/api'

async function request(path, options = {}) {
  const opts = { credentials: 'same-origin', cache: 'no-store', ...options, headers: { ...(options.headers || {}) } }
  if (opts.body !== undefined && typeof opts.body !== 'string' && !(opts.body instanceof FormData)) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(opts.body)
  }
  let res
  try {
    res = await fetch(BASE + path, opts)
  } catch (e) {
    throw new Error('无法连接本地服务，请确认后端已启动（默认 http://127.0.0.1:8000）')
  }
  const text = await res.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = null }
  if (!res.ok) {
    const msg = data?.error?.message || data?.detail || `请求失败（${res.status}）`
    const err = new Error(msg)
    err.status = res.status
    err.code = data?.error?.code
    if (res.status === 401 && !path.startsWith('/auth/')) {
      window.dispatchEvent(new Event('startrail:unauthorized'))
    }
    throw err
  }
  if (!path.startsWith('/auth/') && opts.method && opts.method !== 'GET') window.dispatchEvent(new Event('startrail:change'))
  return data
}

const qs = (params = {}) => {
  const p = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '' && v !== false) p.set(k, String(v))
  })
  const s = p.toString()
  return s ? '?' + s : ''
}

export const api = {
  session: signal => request('/auth/status', { signal }),
  register: body => request('/auth/register', { method: 'POST', body, signal: AbortSignal.timeout(15000) }),
  login: body => request('/auth/login', { method: 'POST', body, signal: AbortSignal.timeout(15000) }),
  logout: () => request('/auth/logout', { method: 'POST', signal: AbortSignal.timeout(10000) }),
  atlas: (scope, focus) => request('/atlas' + qs({ scope, focus })),
  health: signal => request('/health', { signal }),
  getSettings: () => request('/settings'),
  patchSettings: (body) => request('/settings', { method: 'PATCH', body }),
  stats: (scope = 'all') => request('/stats' + qs({ scope })),
  search: (q, scope = 'all', filters = {}) => request('/search' + qs({ q, scope, ...filters })),

  today: (scope = 'real', date = '') => request('/today' + qs({ scope, date })),
  month: (year, month, scope = 'real') => request('/calendar/month' + qs({ year, month, scope })),

  listGrades: (params = {}) => request('/grades' + qs(params)),
  getGrade: id => request('/grades/' + encodeURIComponent(id)),
  getEvent: id => request('/events/' + encodeURIComponent(id)),
  overview: (params = {}) => request('/grades/overview' + qs(params)),
  subjects: (scope = 'real') => request('/grades/subjects' + qs({ scope })),
  createGrade: (body) => request('/grades', { method: 'POST', body }),
  patchGrade: (id, body) => request(`/grades/${id}`, { method: 'PATCH', body }),
  deleteGrade: (id) => request(`/grades/${id}`, { method: 'DELETE' }),
  goals: () => request('/grades/goals'),
  setGoal: (body) => request('/grades/goals', { method: 'POST', body }),
  previewImport: (csv) => request('/grades/import/preview', { method: 'POST', body: { csv } }),
  commitImport: (batch_id, lines) => request('/grades/import/commit', { method: 'POST', body: { batch_id, lines } }),

  listEvents: (params = {}) => request('/events' + qs(params)),
  createEvent: (body) => request('/events', { method: 'POST', body }),
  patchEvent: (id, body) => request(`/events/${id}`, { method: 'PATCH', body }),
  deleteEvent: (id) => request(`/events/${id}`, { method: 'DELETE' }),
  completeEvent: (id, body) => request(`/events/${id}/complete`, { method: 'POST', body }),
  rescheduleEvent: (id, body) => request(`/events/${id}/reschedule`, { method: 'POST', body }),

  listPeople: (params = {}) => request('/people' + qs(params)),
  getPerson: (id) => request(`/people/${id}`),
  createPerson: (body) => request('/people', { method: 'POST', body }),
  patchPerson: (id, body) => request(`/people/${id}`, { method: 'PATCH', body }),
  deletePerson: (id) => request(`/people/${id}`, { method: 'DELETE' }),
  setFollowUp: (id, date) => request(`/people/${id}/follow-up`, { method: 'POST', body: { date } }),
  graph: (scope = 'real') => request('/people/graph' + qs({ scope })),
  linkPeople: (body) => request('/people/link', { method: 'POST', body }),
  deleteLink: (id) => request(`/people/links/${id}`, { method: 'DELETE' }),

  sampleStatus: () => request('/sample/status'),
  loadSample: () => request('/sample/load', { method: 'POST' }),
  clearSample: () => request('/sample/clear', { method: 'POST' }),
  backupFile: () => request('/backup/file', { method: 'POST' }),
  backupList: () => request('/backup/list'),
  restore: (payload) => request('/backup/restore', { method: 'POST', body: { payload } }),
  reset: (scope = 'all', confirm = true) => request('/reset', { method: 'POST', body: { confirm, scope } }),
  exportUrl: '/api/backup/export',

  // ---- t3 · 资料库 / 云盘 ----
  listFiles: (params = {}) => request('/files' + qs(params)),
  getFile: (id) => request(`/files/${id}`),
  createFile: (body) => request('/files', { method: 'POST', body }),
  addFileVersion: (id, body) => request(`/files/${id}/versions`, { method: 'POST', body }),
  retryFileVersion: (id, vid) => request(`/files/${id}/versions/${vid}/retry`, { method: 'POST' }),
  verifyFileVersion: (id, vid) => request(`/files/${id}/versions/${vid}/verify`, { method: 'POST' }),
  deleteRemoteVersion: (id, vid) => request(`/files/${id}/versions/${vid}/remote`, { method: 'DELETE' }),
  fileDownloadUrl: (id, vid = '') => `/api/files/${id}/download` + (vid ? `?version_id=${vid}` : ''),
  cloudConfig: () => request('/cloud/config'),
  saveCloudConfig: (body) => request('/cloud/config', { method: 'POST', body }),
  clearCloudConfig: () => request('/cloud/config', { method: 'DELETE' }),
  probeCloud: () => request('/cloud/probe', { method: 'POST' }),

  // ---- t3 · 日月复盘 ----
  listReviews: (params = {}) => request('/reviews' + qs(params)),
  generateReview: (kind, period) => request('/reviews/generate', { method: 'POST', body: { kind, period } }),
  getReview: (id, version = '') => request(`/reviews/${id}` + qs({ version })),
  patchReview: (id, body) => request(`/reviews/${id}`, { method: 'PATCH', body }),
  regenerateReview: (id) => request(`/reviews/${id}/regenerate`, { method: 'POST' }),
  confirmReviewSuggestion: (id, sid) => request(`/reviews/${id}/suggestions/${sid}/confirm`, { method: 'POST' }),
  dismissReviewSuggestion: (id, sid) => request(`/reviews/${id}/suggestions/${sid}/dismiss`, { method: 'POST' }),
  reviewExportUrl: (id) => `/api/reviews/${id}/export`,

  // ---- t3 · 云端 AI ----
  aiStatus: () => request('/ai/status'),
  saveAiConfig: (body) => request('/ai/config', { method: 'POST', body }),
  confirmAi: () => request('/ai/confirm', { method: 'POST' }),
  clearAi: () => request('/ai/clear', { method: 'POST' }),
  testAi: () => request('/ai/test', { method: 'POST' }),
  listAiPreviews: (review_id = '') => request('/ai/previews' + qs({ review_id })),
  createAiPreview: (review_id, fields) => request('/ai/previews', { method: 'POST', body: { review_id, fields } }),
  getAiPreview: (pid) => request(`/ai/previews/${pid}`),
  cancelAiPreview: (pid) => request(`/ai/previews/${pid}/cancel`, { method: 'POST' }),
  confirmAiPreview: (pid) => request(`/ai/previews/${pid}/confirm`, { method: 'POST' }),

  // ---- t3 · MCP 授权 ----
  mcpTools: () => request('/mcp/tools'),
  mcpClients: () => request('/mcp/clients'),
  createMcpClient: (body) => request('/mcp/clients', { method: 'POST', body }),
  updateMcpClient: (id, body) => request(`/mcp/clients/${id}`, { method: 'PATCH', body }),
  rotateMcpToken: (id) => request(`/mcp/clients/${id}/rotate`, { method: 'POST' }),
  revokeMcpClient: (id) => request(`/mcp/clients/${id}/revoke`, { method: 'POST' }),
  mcpPending: (status = '') => request('/mcp/pending' + qs({ status })),
  confirmMcpPending: (pid) => request(`/mcp/pending/${pid}/confirm`, { method: 'POST' }),
  rejectMcpPending: (pid) => request(`/mcp/pending/${pid}/reject`, { method: 'POST' }),
  mcpAudit: (limit = 200) => request('/mcp/audit' + qs({ limit })),

  // ---- 私密档案馆（独立于 files；不参与云库、搜索与 AI）----
  archiveVaults: (kind = '') => request('/archives' + qs({ kind })),
  createArchiveVault: body => request('/archives', { method: 'POST', body }),
  deleteArchiveVault: id => request('/archives/' + encodeURIComponent(id), { method: 'DELETE' }),
  archiveStats: () => request('/archives/stats/overview'),
  archiveDocuments: (params = {}) => request('/archive-documents' + qs(params)),
  archiveDocument: id => request('/archive-documents/' + encodeURIComponent(id)),
  archivePreview: (id, options = {}) => request('/archive-documents/' + encodeURIComponent(id) + '/preview', options),
  uploadArchiveDocument: (vaultId, form, onProgress) => uploadArchive(vaultId, form, onProgress),
  patchArchiveDocument: (id, body) => request('/archive-documents/' + encodeURIComponent(id), { method: 'PATCH', body }),
  deleteArchiveDocument: id => request('/archive-documents/' + encodeURIComponent(id), { method: 'DELETE' }),
  archiveContentUrl: (id, inline = false) => `/archive-documents/${encodeURIComponent(id)}/content${inline ? '?inline=1' : ''}`,
  archivePageUrl: (id, n) => `/api/archive-documents/${encodeURIComponent(id)}/pages/${n}`,
}

async function uploadArchive(vaultId, form, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', BASE + `/archives/${encodeURIComponent(vaultId)}/documents`)
    xhr.withCredentials = true
    xhr.timeout = 65000
    xhr.upload.onprogress = e => { if (e.lengthComputable && onProgress) onProgress(Math.round(e.loaded / e.total * 100)) }
    xhr.onload = () => {
      let data = null
      try { data = JSON.parse(xhr.responseText) } catch { data = null }
      if (xhr.status >= 200 && xhr.status < 300) { window.dispatchEvent(new Event('startrail:change')); resolve(data); return }
      const err = new Error(data?.error?.message || `导入失败（${xhr.status}）`)
      err.status = xhr.status; err.code = data?.error?.code
      if (xhr.status === 401) window.dispatchEvent(new Event('startrail:unauthorized'))
      reject(err)
    }
    xhr.onerror = () => reject(new Error('无法连接到档案馆服务，请确认本地服务仍在运行。'))
    xhr.ontimeout = () => reject(new Error('导入等待超时，请稍后重试。'))
    xhr.send(form)
  })
}

export async function apiBlob(path, options = {}) {
  let res
  try { res = await fetch(BASE + path, { credentials: 'same-origin', cache: 'no-store', ...options }) }
  catch { throw new Error('无法读取档案馆内容，请检查服务连接。') }
  if (!res.ok) {
    let data = null
    try { data = await res.json() } catch { data = null }
    const err = new Error(data?.error?.message || `无法读取内容（${res.status}）`)
    err.status = res.status; err.code = data?.error?.code
    if (res.status === 401) window.dispatchEvent(new Event('startrail:unauthorized'))
    throw err
  }
  return res.blob()
}

export default api
