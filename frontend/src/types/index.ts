export interface Message {
  id: string
  role: 'user' | 'assistant'
  content: string
  intent: string | null
  outcome: string | null
  answered_by: string | null
  model: string | null
  sources: { title: string; type: string }[] | null
  first_token_ms: number | null
  helpful: boolean | null
  created_at: string
}

export interface Conversation {
  id: string
  session_id: string
  channel: 'web' | 'whatsapp'
  status: 'active' | 'resolved' | 'escalated' | 'closed'
  language: string
  dominant_intent: string
  customer_name: string
  customer_phone: string
  customer_email: string
  is_sample: boolean
  message_count: number
  created_at: string
  updated_at: string
  messages?: Message[]
}

export interface FAQ {
  id: string
  article: string
  language: 'de' | 'en'
  keywords: string
  question: string
  answer: string
  category: string
  is_active: boolean
  hits: number
  created_at: string
}

export interface KBDocument {
  id: string
  title: string
  source_type: 'pdf' | 'text'
  chunk_count: number
  is_indexed: boolean
  created_at: string
}

export interface Handoff {
  id: string
  reference: string
  customer: string
  contact: string
  question: string
  is_sample: boolean
  deliveries: { channel: string; status: 'pending' | 'sent' | 'failed'; attempts: number; error: string }[]
  conversation_id: string
  reason: string
  status: 'awaiting_contact' | 'pending' | 'assigned' | 'resolved'
  assigned_to: string | null
  notes: string | null
  external_ticket_id: string | null
  external_ticket_url: string | null
  helpdesk_provider: string | null
  created_at: string
  resolved_at: string | null
}

type Count = { name: string; count: number }

export interface Metrics {
  days: number
  total: number
  messages: number
  solved: number
  escalated: number
  open: number
  solve_rate: number | null
  response_ms_p50: number | null
  response_ms_p95: number | null
  minutes_saved: number
  minutes_per_ticket: number
  ratings: { up: number; down: number }
  by_day: { date: string; solved: number; escalated: number; open: number }[]
  reasons: Count[]
  topics: Count[]
  channels: Count[]
  languages: Count[]
  answered_by: Count[]
  unanswered: { question: string; count: number }[]
  sample_conversations: number
  llm: { provider: string; models: string[]; requests_today: number; daily_limit: number }
}

export interface AlertChannel { name: string; configured: boolean }

export interface AdminUser {
  id: string
  email: string
  full_name: string
  role: 'admin' | 'agent'
  is_active: boolean
  created_at: string
}

export interface AppSettings {
  business_name: string
  business_hours_start: number
  business_hours_end: number
  business_timezone: string
  alert_email: string
  rate_limit_per_minute: number
}

export type SettingsUpdate = Partial<AppSettings>

export interface AuditLog {
  id: string
  admin_id: string | null
  action: string
  resource_type: string | null
  resource_id: string | null
  detail: string
  created_at: string
}

export interface DataDeletionRequest {
  id: string
  customer_identifier: string
  identifier_type: string
  requested_by: string | null
  status: string
  conversations_anonymized: number
  created_at: string
  completed_at: string | null
}
