import { AdminUser, Analytics, AppSettings, Conversation, FAQ, Handoff, KBDocument, SettingsUpdate } from '../types'

const BASE = '/api/v1'

function getToken(): string | null {
  return localStorage.getItem('admin_token')
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  }
  if (token) headers['Authorization'] = `Bearer ${token}`

  const res = await fetch(`${BASE}${path}`, { ...options, headers })

  if (res.status === 401) {
    localStorage.removeItem('admin_token')
    window.location.href = '/admin/login'
    throw new Error('Unauthorized')
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Request failed' }))
    throw new Error(err.detail || 'Request failed')
  }

  if (res.status === 204) return undefined as T
  return res.json()
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export async function login(email: string, password: string): Promise<{ access_token: string }> {
  const form = new URLSearchParams({ username: email, password })
  const res = await fetch(`${BASE}/auth/token`, {
    method: 'POST',
    body: form,
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })
  if (!res.ok) throw new Error('Invalid credentials')
  return res.json()
}

export async function getMe() {
  return request<{ email: string; role: string; full_name: string }>('/auth/me')
}

// ── Chat ──────────────────────────────────────────────────────────────────────

export async function sendMessage(payload: {
  message: string
  session_id?: string
  channel?: string
  customer_name?: string
}) {
  return request('/chat/message', { method: 'POST', body: JSON.stringify(payload) })
}

// ── Admin ─────────────────────────────────────────────────────────────────────

export async function getConversations(params?: {
  status?: string
  channel?: string
  limit?: number
  offset?: number
}): Promise<Conversation[]> {
  const q = new URLSearchParams()
  if (params?.status) q.set('status', params.status)
  if (params?.channel) q.set('channel', params.channel)
  if (params?.limit) q.set('limit', String(params.limit))
  if (params?.offset) q.set('offset', String(params.offset))
  return request(`/admin/conversations?${q}`)
}

export async function getConversation(id: string): Promise<Conversation> {
  return request(`/admin/conversations/${id}`)
}

export async function updateConversationStatus(id: string, status: string) {
  return request(`/admin/conversations/${id}/status?status=${status}`, { method: 'PATCH' })
}

export async function getHandoffs(status?: string): Promise<Handoff[]> {
  return request(`/admin/handoffs${status ? `?status=${status}` : ''}`)
}

export async function resolveHandoff(id: string, notes = '', assigned_to?: string) {
  return request(`/admin/handoffs/${id}/resolve`, {
    method: 'POST',
    body: JSON.stringify({ notes, assigned_to }),
  })
}

export async function getAnalytics(days = 30): Promise<Analytics> {
  return request(`/admin/analytics?days=${days}`)
}

// ── Knowledge Base ─────────────────────────────────────────────────────────────

export async function getFAQs(activeOnly = false): Promise<FAQ[]> {
  return request(`/kb/faqs${activeOnly ? '?active_only=true' : ''}`)
}

export async function createFAQ(data: { question: string; answer: string; category: string }): Promise<FAQ> {
  return request('/kb/faqs', { method: 'POST', body: JSON.stringify(data) })
}

export async function updateFAQ(id: string, data: Partial<FAQ>): Promise<FAQ> {
  return request(`/kb/faqs/${id}`, { method: 'PUT', body: JSON.stringify(data) })
}

export async function deleteFAQ(id: string) {
  return request(`/kb/faqs/${id}`, { method: 'DELETE' })
}

export async function getDocuments(): Promise<KBDocument[]> {
  return request('/kb/documents')
}

export async function uploadDocument(file: File, title?: string): Promise<KBDocument> {
  const token = getToken()
  const form = new FormData()
  form.append('file', file)
  if (title) form.append('title', title)
  const res = await fetch(`${BASE}/kb/documents/upload`, {
    method: 'POST',
    body: form,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })
  if (!res.ok) throw new Error('Upload failed')
  return res.json()
}

export async function deleteDocument(id: string) {
  return request(`/kb/documents/${id}`, { method: 'DELETE' })
}

// ── Users ─────────────────────────────────────────────────────────────────────

export async function getUsers(): Promise<AdminUser[]> {
  return request('/admin/users')
}

export async function createUser(data: {
  email: string
  password: string
  full_name?: string
  role?: string
}): Promise<AdminUser> {
  const q = new URLSearchParams({ email: data.email, password: data.password })
  if (data.full_name) q.set('full_name', data.full_name)
  if (data.role) q.set('role', data.role)
  return request(`/admin/users?${q}`, { method: 'POST' })
}

// ── Settings ──────────────────────────────────────────────────────────────────

export async function getSettings(): Promise<AppSettings> {
  return request('/settings')
}

export async function saveSettings(data: SettingsUpdate): Promise<AppSettings> {
  return request('/settings', { method: 'PUT', body: JSON.stringify(data) })
}
