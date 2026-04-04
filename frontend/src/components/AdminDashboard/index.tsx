import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  MessageSquare, AlertTriangle, CheckCircle, TrendingUp,
  ArrowRight, Clock, Bot,
} from 'lucide-react'
import { getAnalytics, getHandoffs, getConversations } from '../../api/client'
import { Analytics, Conversation, Handoff } from '../../types'
import { format } from 'date-fns'
import { cn } from '../../utils/cn'
import toast from 'react-hot-toast'

export function Dashboard() {
  const [analytics, setAnalytics] = useState<Analytics | null>(null)
  const [pendingHandoffs, setPendingHandoffs] = useState<Handoff[]>([])
  const [recentConvs, setRecentConvs] = useState<Conversation[]>([])

  useEffect(() => {
    Promise.all([
      getAnalytics(7),
      getHandoffs('pending'),
      getConversations({ limit: 5 }),
    ])
      .then(([a, h, c]) => {
        setAnalytics(a)
        setPendingHandoffs(h)
        setRecentConvs(c)
      })
      .catch(() => toast.error('Failed to load dashboard'))
  }, [])

  const statCards = analytics
    ? [
        {
          label: 'Conversations (7d)',
          value: analytics.total_conversations,
          icon: <MessageSquare className="w-5 h-5 text-brand-600" />,
          bg: 'bg-brand-50',
        },
        {
          label: 'Pending Handoffs',
          value: pendingHandoffs.length,
          icon: <AlertTriangle className="w-5 h-5 text-amber-600" />,
          bg: 'bg-amber-50',
        },
        {
          label: 'Resolved',
          value: analytics.resolved_conversations,
          icon: <CheckCircle className="w-5 h-5 text-green-600" />,
          bg: 'bg-green-50',
        },
        {
          label: 'Total Messages',
          value: analytics.total_messages,
          icon: <TrendingUp className="w-5 h-5 text-purple-600" />,
          bg: 'bg-purple-50',
        },
      ]
    : []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-gray-900">Dashboard</h1>
        <div className="flex items-center gap-2 text-sm text-gray-500">
          <Bot className="w-4 h-4 text-green-500" />
          AI Support Active
        </div>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {statCards.map((card) => (
          <div key={card.label} className="card p-4">
            <div className={cn('w-9 h-9 rounded-lg flex items-center justify-center mb-3', card.bg)}>
              {card.icon}
            </div>
            <p className="text-2xl font-bold text-gray-900">{card.value}</p>
            <p className="text-sm text-gray-500 mt-0.5">{card.label}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Pending handoffs */}
        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-gray-800">Pending Handoffs</h2>
            <Link to="/admin/handoffs" className="text-sm text-brand-600 hover:underline flex items-center gap-1">
              View all <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          {pendingHandoffs.length === 0 ? (
            <div className="text-center py-6">
              <CheckCircle className="w-10 h-10 text-green-400 mx-auto mb-2" />
              <p className="text-gray-500 text-sm">No pending handoffs</p>
            </div>
          ) : (
            <div className="space-y-2">
              {pendingHandoffs.slice(0, 5).map((h) => (
                <Link
                  key={h.id}
                  to={`/admin/conversations/${h.conversation_id}`}
                  className="flex items-center gap-3 p-3 rounded-lg hover:bg-gray-50 transition-colors"
                >
                  <div className="w-2 h-2 bg-amber-400 rounded-full flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-800 truncate">
                      {h.reason.replace('_', ' ')}
                    </p>
                    <p className="text-xs text-gray-400">{format(new Date(h.created_at), 'HH:mm')}</p>
                  </div>
                  <ArrowRight className="w-4 h-4 text-gray-300 flex-shrink-0" />
                </Link>
              ))}
            </div>
          )}
        </div>

        {/* Recent conversations */}
        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-gray-800">Recent Conversations</h2>
            <Link to="/admin/conversations" className="text-sm text-brand-600 hover:underline flex items-center gap-1">
              View all <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          <div className="space-y-2">
            {recentConvs.map((conv) => (
              <Link
                key={conv.id}
                to={`/admin/conversations/${conv.id}`}
                className="flex items-center gap-3 p-3 rounded-lg hover:bg-gray-50 transition-colors"
              >
                <div className="w-8 h-8 bg-brand-100 rounded-full flex items-center justify-center flex-shrink-0 text-xs font-bold text-brand-700">
                  {(conv.customer_name?.[0] || conv.session_id[0]).toUpperCase()}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 truncate">
                    {conv.customer_name || `Session ${conv.session_id.slice(0, 8)}`}
                  </p>
                  <p className="text-xs text-gray-400">{conv.dominant_intent} • {conv.status}</p>
                </div>
                <div className="flex items-center gap-1 text-xs text-gray-400 flex-shrink-0">
                  <Clock className="w-3 h-3" />
                  {format(new Date(conv.updated_at), 'HH:mm')}
                </div>
              </Link>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
