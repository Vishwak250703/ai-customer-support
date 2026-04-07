import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, CheckCircle, ArrowRight, RefreshCw, ExternalLink } from 'lucide-react'
import { format } from 'date-fns'
import { getHandoffs, resolveHandoff } from '../../api/client'
import { Handoff } from '../../types'
import { cn } from '../../utils/cn'
import toast from 'react-hot-toast'

const statusColors: Record<string, string> = {
  pending: 'bg-amber-100 text-amber-700',
  assigned: 'bg-blue-100 text-blue-700',
  resolved: 'bg-green-100 text-green-700',
}

export function HandoffsPage() {
  const [handoffs, setHandoffs] = useState<Handoff[]>([])
  const [statusFilter, setStatusFilter] = useState('pending')
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const data = await getHandoffs(statusFilter || undefined)
      setHandoffs(data)
    } catch {
      toast.error('Failed to load handoffs')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [statusFilter])

  const handleResolve = async (id: string) => {
    try {
      await resolveHandoff(id, 'Resolved by admin')
      toast.success('Handoff resolved')
      load()
    } catch {
      toast.error('Failed to resolve')
    }
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-gray-900">Handoffs</h1>
        <div className="flex items-center gap-3">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="input-base w-36"
          >
            <option value="pending">Pending</option>
            <option value="assigned">Assigned</option>
            <option value="resolved">Resolved</option>
            <option value="">All</option>
          </select>
          <button onClick={load} className="btn-secondary">
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="card p-4 animate-pulse">
              <div className="h-4 bg-gray-200 rounded w-1/3 mb-2" />
              <div className="h-3 bg-gray-100 rounded w-1/2" />
            </div>
          ))}
        </div>
      ) : handoffs.length === 0 ? (
        <div className="card p-12 text-center">
          <CheckCircle className="w-12 h-12 text-green-400 mx-auto mb-3" />
          <p className="text-gray-500">No {statusFilter} handoffs</p>
        </div>
      ) : (
        <div className="space-y-3">
          {handoffs.map((h) => (
            <div key={h.id} className="card p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3">
                  <AlertTriangle className="w-5 h-5 text-amber-500 flex-shrink-0 mt-0.5" />
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <span className={cn('text-xs px-2 py-0.5 rounded-full font-medium', statusColors[h.status])}>
                        {h.status}
                      </span>
                      <span className="text-sm font-medium text-gray-800 capitalize">
                        {h.reason.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <p className="text-xs text-gray-500">
                      Created {format(new Date(h.created_at), 'MMM d, HH:mm')}
                      {h.assigned_to && ` • Assigned to ${h.assigned_to}`}
                    </p>
                    {h.notes && <p className="text-sm text-gray-600 mt-1">{h.notes}</p>}
                    {h.external_ticket_url && (
                      <a
                        href={h.external_ticket_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-brand-600 hover:underline mt-1"
                      >
                        <ExternalLink className="w-3 h-3" />
                        {h.helpdesk_provider === 'zendesk' ? 'Zendesk' : 'Freshdesk'} #{h.external_ticket_id}
                      </a>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2 flex-shrink-0">
                  <Link
                    to={`/admin/conversations/${h.conversation_id}`}
                    className="btn-secondary text-xs py-1"
                  >
                    View <ArrowRight className="w-3 h-3" />
                  </Link>
                  {h.status === 'pending' && (
                    <button
                      onClick={() => handleResolve(h.id)}
                      className="btn-primary text-xs py-1"
                    >
                      <CheckCircle className="w-3 h-3" />
                      Resolve
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
