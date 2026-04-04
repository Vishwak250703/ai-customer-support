import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageSquare, Filter, RefreshCw } from 'lucide-react'
import { format } from 'date-fns'
import { getConversations } from '../../api/client'
import { Conversation } from '../../types'
import { cn } from '../../utils/cn'
import toast from 'react-hot-toast'

const statusColors: Record<string, string> = {
  active: 'bg-green-100 text-green-700',
  resolved: 'bg-gray-100 text-gray-600',
  escalated: 'bg-amber-100 text-amber-700',
  closed: 'bg-red-100 text-red-700',
}

const sentimentEmoji: Record<string, string> = {
  positive: '😊',
  negative: '😞',
  neutral: '😐',
}

export function ConversationList() {
  const [convs, setConvs] = useState<Conversation[]>([])
  const [loading, setLoading] = useState(true)
  const [statusFilter, setStatusFilter] = useState('')
  const [channelFilter, setChannelFilter] = useState('')

  const load = async () => {
    setLoading(true)
    try {
      const data = await getConversations({
        status: statusFilter || undefined,
        channel: channelFilter || undefined,
        limit: 100,
      })
      setConvs(data)
    } catch {
      toast.error('Failed to load conversations')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [statusFilter, channelFilter])

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-gray-900">Conversations</h1>
        <div className="flex items-center gap-3">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="input-base w-36"
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="resolved">Resolved</option>
            <option value="escalated">Escalated</option>
            <option value="closed">Closed</option>
          </select>
          <select
            value={channelFilter}
            onChange={(e) => setChannelFilter(e.target.value)}
            className="input-base w-36"
          >
            <option value="">All channels</option>
            <option value="web">Web</option>
            <option value="whatsapp">WhatsApp</option>
          </select>
          <button onClick={load} className="btn-secondary">
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
        </div>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[...Array(5)].map((_, i) => (
            <div key={i} className="card p-4 animate-pulse">
              <div className="h-4 bg-gray-200 rounded w-1/3 mb-2" />
              <div className="h-3 bg-gray-100 rounded w-2/3" />
            </div>
          ))}
        </div>
      ) : convs.length === 0 ? (
        <div className="card p-12 text-center">
          <MessageSquare className="w-12 h-12 text-gray-300 mx-auto mb-3" />
          <p className="text-gray-500">No conversations yet</p>
        </div>
      ) : (
        <div className="space-y-2">
          {convs.map((conv) => (
            <Link
              key={conv.id}
              to={`/admin/conversations/${conv.id}`}
              className="card p-4 flex items-center gap-4 hover:shadow-md transition-shadow group"
            >
              <div className="w-10 h-10 bg-brand-100 rounded-full flex items-center justify-center flex-shrink-0">
                <MessageSquare className="w-5 h-5 text-brand-600" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1">
                  <p className="font-medium text-sm text-gray-900 truncate">
                    {conv.customer_name || `Session ${conv.session_id.slice(0, 8)}`}
                  </p>
                  <span className={cn('text-xs px-2 py-0.5 rounded-full font-medium', statusColors[conv.status])}>
                    {conv.status}
                  </span>
                  <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full">
                    {conv.channel}
                  </span>
                </div>
                <p className="text-xs text-gray-500 flex items-center gap-3">
                  <span>{conv.message_count} messages</span>
                  <span>Intent: {conv.dominant_intent}</span>
                  <span>Lang: {conv.language}</span>
                </p>
              </div>
              <div className="text-right flex-shrink-0">
                <p className="text-xs text-gray-400">
                  {format(new Date(conv.updated_at), 'MMM d, HH:mm')}
                </p>
                <p className="text-sm mt-1">
                  {conv.sentiment_score > 0.2 ? '😊' : conv.sentiment_score < -0.2 ? '😞' : '😐'}
                </p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
