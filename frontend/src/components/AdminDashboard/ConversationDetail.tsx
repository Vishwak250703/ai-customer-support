import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, Bot, User, UserCheck, CheckCircle } from 'lucide-react'
import { format } from 'date-fns'
import { getConversation, updateConversationStatus, resolveHandoff, getHandoffs } from '../../api/client'
import { Conversation, Handoff } from '../../types'
import { cn } from '../../utils/cn'
import { useCan } from '../../store/useStore'
import toast from 'react-hot-toast'

export function ConversationDetail() {
  const { id } = useParams<{ id: string }>()
  const canEdit = useCan('agent')
  const [conv, setConv] = useState<Conversation | null>(null)
  const [handoffs, setHandoffs] = useState<Handoff[]>([])
  const [loading, setLoading] = useState(true)

  const load = async () => {
    if (!id) return
    try {
      const [c, h] = await Promise.all([
        getConversation(id),
        getHandoffs(),
      ])
      setConv(c)
      setHandoffs(h.filter((hf) => hf.conversation_id === id && hf.status !== 'resolved'))
    } catch {
      toast.error('Failed to load conversation')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [id])

  const handleResolve = async () => {
    if (!id) return
    try {
      await updateConversationStatus(id, 'resolved')
      for (const h of handoffs) {
        await resolveHandoff(h.id, 'Resolved by admin')
      }
      toast.success('Conversation resolved')
      load()
    } catch {
      toast.error('Failed to resolve')
    }
  }

  if (loading) return <div className="animate-pulse p-8"><div className="h-8 bg-gray-200 rounded w-1/3" /></div>
  if (!conv) return <div className="p-8 text-gray-500">Conversation not found</div>

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Link to="/admin/conversations" className="btn-secondary !p-2">
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div>
            <h1 className="text-xl font-bold text-gray-900">
              {conv.customer_name || `Visitor ${conv.id.slice(0, 6)}`}
            </h1>
            <p className="text-sm text-gray-500">
              {conv.channel} • {conv.status} • {conv.language}
            </p>
          </div>
        </div>
        {canEdit && conv.status !== 'resolved' && (
          <button onClick={handleResolve} className="btn-primary">
            <CheckCircle className="w-4 h-4" />
            Mark Resolved
          </button>
        )}
      </div>

      {/* Handoff alerts */}
      {handoffs.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 mb-4 flex items-center gap-3">
          <UserCheck className="w-5 h-5 text-amber-600 flex-shrink-0" />
          <p className="text-amber-800 text-sm font-medium">
            This conversation has {handoffs.length} pending handoff request(s).
          </p>
        </div>
      )}

      {/* Messages */}
      <div className="card p-4 space-y-4 max-h-[600px] overflow-y-auto">
        {conv.messages?.map((msg) => (
          <div
            key={msg.id}
            className={cn('flex gap-3', msg.role === 'user' ? 'flex-row-reverse' : 'flex-row')}
          >
            <div
              className={cn(
                'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0',
                msg.role === 'user' ? 'bg-brand-600' : 'bg-gray-200',
              )}
            >
              {msg.role === 'user' ? (
                <User className="w-4 h-4 text-white" />
              ) : (
                <Bot className="w-4 h-4 text-gray-600" />
              )}
            </div>
            <div className={cn('max-w-[75%]', msg.role === 'user' ? 'items-end' : 'items-start', 'flex flex-col')}>
              <div
                className={cn(
                  'px-4 py-2.5 rounded-2xl text-sm whitespace-pre-wrap',
                  msg.role === 'user'
                    ? 'bg-brand-600 text-white rounded-br-sm'
                    : 'bg-gray-100 text-gray-800 rounded-bl-sm',
                )}
              >
                {msg.content}
              </div>
              <p className="text-xs text-gray-400 mt-1 flex flex-wrap gap-x-3">
                {format(new Date(msg.created_at), 'HH:mm')}
                {msg.outcome && <span>{msg.outcome}</span>}
                {msg.answered_by && <span>by {msg.model || msg.answered_by.replace('_', ' ')}</span>}
                {msg.first_token_ms != null && <span>{msg.first_token_ms} ms</span>}
                {msg.sources?.[0] && <span>Source: {msg.sources[0].title}</span>}
                {msg.helpful != null && <span>{msg.helpful ? 'Rated helpful' : 'Rated not helpful'}</span>}
              </p>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
