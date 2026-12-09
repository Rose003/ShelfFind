// API client: same-origin session cookie + CSRF header on writes. Throws ApiError with the server's message.
export class ApiError extends Error {
  constructor(message, { status, data } = {}) {
    super(message)
    this.status = status
    this.data = data
    this.retryable = Boolean(data?.retryable) || status === undefined
    this.simulated = Boolean(data?.simulated_outage)
  }
}

function csrfToken() {
  const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : ''
}

async function request(path, { method = 'GET', params, body, signal } = {}) {
  const url = new URL(path, window.location.origin)
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '' && v !== false) url.searchParams.set(k, v === true ? '1' : v)
  })
  const headers = { Accept: 'application/json' }
  if (method !== 'GET') {
    headers['X-CSRFToken'] = csrfToken()
    if (body !== undefined) headers['Content-Type'] = 'application/json'
  }
  let res
  try {
    res = await fetch(url, { method, signal, headers, credentials: 'same-origin', body: body !== undefined ? JSON.stringify(body) : undefined })
  } catch (err) {
    if (err.name === 'AbortError') throw err
    throw new ApiError("We couldn't reach the server. Check your connection and try again.")
  }
  let data = null
  try { data = await res.json() } catch { /* empty or non-JSON body */ }
  if (!res.ok) throw new ApiError(data?.error || `Something went wrong (HTTP ${res.status}).`, { status: res.status, data })
  return data
}

const post = (path, body) => request(path, { method: 'POST', body: body ?? {} })

export const api = {
  me: () => request('/api/auth/me'),
  signup: (body) => post('/api/auth/signup', body),
  signin: (email, password) => post('/api/auth/signin', { email, password }),
  signout: () => post('/api/auth/signout'),

  searchBooks: (params, signal) => request('/api/books', { params, signal }),
  identifyCover: (lines, outage, signal) =>
    request('/api/books/identify', { method: 'POST', params: { simulate_outage: outage }, body: { lines }, signal }),
  libraries: (params, signal) => request('/api/libraries', { params, signal }),

  createRequest: (book, library) => post('/api/requests', { book, library }),
  myRequests: () => request('/api/requests/mine'),
  getRequest: (ref) => request(`/api/requests/${encodeURIComponent(ref)}`),
  openRequests: () => request('/api/requests/open'),
  contribute: (ref, body) => post(`/api/requests/${encodeURIComponent(ref)}/contributions`, body),

  reviewQueue: (status) => request('/api/reviews', { params: { status } }),
  approve: (id, note) => post(`/api/reviews/${id}/approve`, { note }),
  reject: (id, note) => post(`/api/reviews/${id}/reject`, { note }),

  notifications: () => request('/api/notifications'),
  setRead: (id, isRead) => post(`/api/notifications/${id}/read`, { is_read: isRead }),
  readAll: () => post('/api/notifications/read-all'),
}
