import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle, ExternalLink, RefreshCw } from 'lucide-react'
import { format } from 'date-fns'
import toast from 'react-hot-toast'
import { getHandoffs, resendAlert, resolveHandoff } from '../../api/client'
import { useCan } from '../../store/useStore'
import { Handoff } from '../../types'
import { cn } from '../../utils/cn'

const STATUS: Record<Handoff['status'], { label: string; style: string }> = {
  awaiting_contact: { label: 'No contact yet', style: 'bg-gray-100 text-gray-700' },
  pending: { label: 'To do', style: 'bg-amber-100 text-amber-800' },
  assigned: { label: 'In progress', style: 'bg-blue-100 text-blue-800' },
  resolved: { label: 'Done', style: 'bg-green-100 text-green-800' },
}
const REASONS: Record<string, string> = {
  no_answer: "Bot didn't know the answer", needs_human: 'Needs a staff action', customer_request: 'Asked for a person',
  angry_customer: 'Angry customer', safety: 'Safety issue', legal: 'Legal matter', privacy_request: 'Privacy request',
  billing_problem: 'Billing problem',
}

export function HandoffsPage() {
  const [handoffs, setHandoffs] = useState<Handoff[] | null>(null)
  const [status, setStatus] = useState('pending')
  const canEdit = useCan('agent')

  const load = () => getHandoffs(status || undefined).then(setHandoffs).catch(() => toast.error('Handoffs could not be loaded'))
  useEffect(() => { load() }, [status])

  const act = async (action: () => Promise<unknown>, done: string) => {
    try {
      await action()
      toast.success(done)
      load()
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'That did not work')
    }
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <h1 className="text-xl font-bold text-gray-900">Handoffs</h1>
        <div className="flex gap-2">
          <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value)} className="input-base !w-44">
            {Object.entries(STATUS).map(([key, s]) => <option key={key} value={key}>{s.label}</option>)}
            <option value="">All</option>
          </select>
          <button onClick={load} className="btn-secondary" aria-label="Refresh"><RefreshCw className="w-4 h-4" /></button>
        </div>
      </div>

      {handoffs === null ? <p className="text-gray-500">Loading…</p> : handoffs.length === 0 ? (
        <div className="card p-10 text-center text-gray-600">Nothing here. New handoffs appear when the bot passes a chat to your team.</div>
      ) : (
        <ul className="space-y-3">
          {handoffs.map((h) => (
            <li key={h.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={cn('text-xs px-2 py-0.5 rounded-full font-medium', STATUS[h.status].style)}>{STATUS[h.status].label}</span>
                    <span className={cn('text-sm font-semibold', h.reason === 'safety' ? 'text-red-700' : 'text-gray-900')}>{REASONS[h.reason] ?? h.reason}</span>
                    <span className="text-xs text-gray-500">{h.reference}, {format(new Date(h.created_at), 'd MMM HH:mm')}{h.is_sample && ', sample'}</span>
                  </div>
                  {h.question && <p className="text-sm text-gray-800 mt-2">“{h.question}”</p>}
                  <p className="text-sm text-gray-600 mt-1">{[h.customer, h.contact].filter(Boolean).join(', ') || 'The customer has not left an email address.'}</p>
                  {h.deliveries.length > 0 && (
                    <p className="text-xs mt-2 flex flex-wrap gap-x-4 gap-y-1">
                      {h.deliveries.map((d) => (
                        <span key={d.channel} className={d.status === 'failed' ? 'text-red-700' : 'text-gray-600'}>
                          {d.channel}: {d.status === 'failed' ? `failed (${d.error})` : d.status}
                          {d.status === 'failed' && canEdit && (
                            <button className="underline ml-2" onClick={() => act(() => resendAlert(h.id), 'Sending again')}>Send again</button>
                          )}
                        </span>
                      ))}
                    </p>
                  )}
                  {h.external_ticket_url && (
                    <a href={h.external_ticket_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs underline mt-1">
                      <ExternalLink className="w-3 h-3" /> {h.helpdesk_provider} #{h.external_ticket_id}
                    </a>
                  )}
                </div>
                <div className="flex gap-2">
                  <Link to={`/admin/conversations/${h.conversation_id}`} className="btn-secondary">Open chat</Link>
                  {canEdit && h.status !== 'resolved' && (
                    <button onClick={() => act(() => resolveHandoff(h.id), 'Marked as done')} className="btn-primary">
                      <CheckCircle className="w-4 h-4" /> Mark as done
                    </button>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
