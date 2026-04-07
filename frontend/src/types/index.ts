export interface Message {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  intent?: string
  confidence?: number
  requires_handoff?: boolean
  sentiment?: string
  suggestions?: string[]
  sources?: string[]
  created_at: string
}

export interface Conversation {
  id: string
  session_id: string
  channel: 'web' | 'whatsapp'
  status: 'active' | 'resolved' | 'escalated' | 'closed'
  language: string
  sentiment_score: number
  dominant_intent: string
  customer_name: string
  customer_phone: string
  message_count: number
  created_at: string
  updated_at: string
  messages?: Message[]
}

export interface FAQ {
  id: string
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
  source_type: 'pdf' | 'text' | 'url' | 'faq'
  chunk_count: number
  is_indexed: boolean
  created_at: string
}

export interface Handoff {
  id: string
  conversation_id: string
  reason: string
  status: 'pending' | 'assigned' | 'resolved'
  assigned_to: string | null
  notes: string
  external_ticket_id: string | null
  external_ticket_url: string | null
  helpdesk_provider: string | null
  created_at: string
  resolved_at: string | null
}

export interface Analytics {
  total_conversations: number
  active_conversations: number
  resolved_conversations: number
  escalated_conversations: number
  avg_sentiment: number
  total_messages: number
  handoff_rate: number
  top_intents: { intent: string; count: number }[]
  conversations_by_day: { date: string; count: number }[]
  channel_breakdown: Record<string, number>
}

export interface AdminUser {
  id: string
  email: string
  full_name: string
  role: 'admin' | 'agent'
  is_active: boolean
  created_at: string
}

export interface ChatResponse {
  session_id: string
  message: string
  intent: string
  confidence: number
  requires_handoff: boolean
  sentiment: string
  language: string
  suggestions: string[]
  sources: string[]
}

export interface AppSettings {
  business_name: string
  business_hours_start: number
  business_hours_end: number
  business_timezone: string
  confidence_threshold: number
  ai_model: string
  fast_ai_model: string
  whatsapp_phone_id: string
  whatsapp_verify_token: string
  alert_email: string
  rate_limit_per_minute: number
  // Helpdesk
  helpdesk_provider: string
  zendesk_subdomain: string
  zendesk_email: string
  freshdesk_domain: string
}

export interface SettingsUpdate extends Partial<AppSettings> {
  whatsapp_token?: string         // write-only
  zendesk_api_token?: string      // write-only
  freshdesk_api_key?: string      // write-only
}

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
