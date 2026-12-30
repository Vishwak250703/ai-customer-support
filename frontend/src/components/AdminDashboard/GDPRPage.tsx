import { useEffect, useState } from 'react'
import { Shield, Download, Trash2, RefreshCw, AlertTriangle, ClipboardList } from 'lucide-react'
import { format } from 'date-fns'
import toast from 'react-hot-toast'
import { gdprExport, gdprDelete, getAuditLog, getDeletionRequests } from '../../api/client'
import { AuditLog, DataDeletionRequest } from '../../types'

type Tab = 'search' | 'audit' | 'requests'

export function GDPRPage() {
  const [tab, setTab] = useState<Tab>('search')

  // Search state
  const [identifier, setIdentifier] = useState('')
  const [identifierType, setIdentifierType] = useState('email')
  const [exporting, setExporting] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteResult, setDeleteResult] = useState<{ conversations_anonymized: number; messages_anonymized: number; orders_anonymized: number } | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)

  // Audit log state
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([])
  const [auditLoading, setAuditLoading] = useState(false)

  // Deletion requests state
  const [deletionRequests, setDeletionRequests] = useState<DataDeletionRequest[]>([])
  const [drLoading, setDrLoading] = useState(false)

  useEffect(() => {
    if (tab === 'audit') loadAuditLog()
    if (tab === 'requests') loadDeletionRequests()
  }, [tab])

  const loadAuditLog = async () => {
    setAuditLoading(true)
    try {
      setAuditLogs(await getAuditLog())
    } catch {
      toast.error('Failed to load audit log')
    } finally {
      setAuditLoading(false)
    }
  }

  const loadDeletionRequests = async () => {
    setDrLoading(true)
    try {
      setDeletionRequests(await getDeletionRequests())
    } catch {
      toast.error('Failed to load deletion requests')
    } finally {
      setDrLoading(false)
    }
  }

  const handleExport = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!identifier.trim()) return
    setExporting(true)
    try {
      await gdprExport(identifier.trim(), identifierType)
      toast.success('Export downloaded')
    } catch {
      toast.error('Export failed')
    } finally {
      setExporting(false)
    }
  }

  const handleDelete = async () => {
    if (!identifier.trim()) return
    setDeleting(true)
    setDeleteResult(null)
    try {
      const res = await gdprDelete(identifier.trim(), identifierType)
      setDeleteResult(res)
      setConfirmDelete(false)
      toast.success('Customer data anonymised successfully')
    } catch {
      toast.error('Anonymisation failed')
    } finally {
      setDeleting(false)
    }
  }

  const tabClass = (t: Tab) =>
    `px-4 py-2 text-sm font-medium rounded-t-lg border-b-2 transition-colors ${
      tab === t
        ? 'border-brand-600 text-brand-600'
        : 'border-transparent text-gray-500 hover:text-gray-700'
    }`

  return (
    <div className="max-w-3xl">
      <div className="flex items-center gap-3 mb-6">
        <Shield className="w-6 h-6 text-brand-600" />
        <h1 className="text-xl font-bold text-gray-900">GDPR Compliance</h1>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-gray-200 mb-6">
        <button className={tabClass('search')} onClick={() => setTab('search')}>
          Customer Data
        </button>
        <button className={tabClass('audit')} onClick={() => setTab('audit')}>
          Audit Log
        </button>
        <button className={tabClass('requests')} onClick={() => setTab('requests')}>
          Deletion Requests
        </button>
      </div>

      {/* ── Customer Data tab ─────────────────────────────────────────────── */}
      {tab === 'search' && (
        <div className="space-y-6">
          <div className="card p-5">
            <h2 className="font-semibold text-gray-800 mb-1">Look up customer data</h2>
            <p className="text-sm text-gray-500 mb-4">
              Search by phone number, session ID, or email address to export or anonymise a customer's data.
            </p>
            <form onSubmit={handleExport} className="space-y-4">
              <div className="flex gap-3">
                <select
                  className="input-base w-40 flex-shrink-0"
                  value={identifierType}
                  onChange={(e) => { setIdentifierType(e.target.value); setDeleteResult(null); setConfirmDelete(false) }}
                >
                  <option value="phone">Phone</option>
                  <option value="session_id">Session ID</option>
                  <option value="email">Email</option>
                </select>
                <input
                  type="text"
                  className="input-base flex-1"
                  placeholder={
                    identifierType === 'phone' ? '+1234567890'
                    : identifierType === 'session_id' ? 'session-uuid'
                    : 'customer@example.com'
                  }
                  value={identifier}
                  onChange={(e) => { setIdentifier(e.target.value); setDeleteResult(null); setConfirmDelete(false) }}
                  required
                />
              </div>

              <div className="flex gap-3 flex-wrap">
                <button type="submit" className="btn-secondary" disabled={exporting || !identifier.trim()}>
                  {exporting ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
                  {exporting ? 'Exporting…' : 'Export Data (JSON)'}
                </button>

                {!confirmDelete ? (
                  <button
                    type="button"
                    className="btn-danger"
                    disabled={!identifier.trim()}
                    onClick={() => setConfirmDelete(true)}
                  >
                    <Trash2 className="w-4 h-4" />
                    Anonymise Data
                  </button>
                ) : (
                  <div className="flex items-center gap-2 bg-red-50 border border-red-200 rounded-lg px-4 py-2">
                    <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0" />
                    <span className="text-sm text-red-700 font-medium">This is irreversible. Confirm?</span>
                    <button
                      type="button"
                      className="ml-2 text-sm font-medium text-red-600 hover:text-red-800 underline"
                      disabled={deleting}
                      onClick={handleDelete}
                    >
                      {deleting ? 'Anonymising…' : 'Yes, anonymise'}
                    </button>
                    <button
                      type="button"
                      className="text-sm text-gray-500 hover:text-gray-700"
                      onClick={() => setConfirmDelete(false)}
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            </form>

            {deleteResult && (
              <div className="mt-4 bg-green-50 border border-green-200 rounded-lg p-4">
                <p className="text-sm font-medium text-green-800 mb-1">Anonymisation complete</p>
                <ul className="text-sm text-green-700 space-y-0.5 list-disc list-inside">
                  <li>{deleteResult.conversations_anonymized} conversations anonymised</li>
                  <li>{deleteResult.messages_anonymized} messages anonymised</li>
                  <li>{deleteResult.orders_anonymized} orders anonymised</li>
                </ul>
              </div>
            )}
          </div>

          <div className="card p-5 bg-blue-50 border-blue-100">
            <h3 className="font-medium text-blue-800 mb-2">Identifier types explained</h3>
            <ul className="text-sm text-blue-700 space-y-1">
              <li><strong>Phone</strong> — matches conversations + orders by customer phone number</li>
              <li><strong>Session ID</strong> — matches a single conversation by its session UUID</li>
              <li><strong>Email</strong> — matches orders only (conversations don't store email)</li>
            </ul>
          </div>
        </div>
      )}

      {/* ── Audit Log tab ─────────────────────────────────────────────────── */}
      {tab === 'audit' && (
        <div>
          <div className="flex justify-end mb-4">
            <button onClick={loadAuditLog} className="btn-secondary" disabled={auditLoading}>
              <RefreshCw className={`w-4 h-4 ${auditLoading ? 'animate-spin' : ''}`} />
            </button>
          </div>

          {auditLoading ? (
            <div className="space-y-2">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="card p-3 animate-pulse h-12 bg-gray-100" />
              ))}
            </div>
          ) : auditLogs.length === 0 ? (
            <div className="card p-12 text-center">
              <ClipboardList className="w-10 h-10 text-gray-300 mx-auto mb-2" />
              <p className="text-gray-400">No audit log entries yet</p>
            </div>
          ) : (
            <div className="card overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 border-b border-gray-100">
                  <tr>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Time</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Admin</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Action</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Detail</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {auditLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-gray-50">
                      <td className="px-4 py-2.5 text-gray-500 whitespace-nowrap">
                        {format(new Date(log.created_at), 'MMM d, HH:mm')}
                      </td>
                      <td className="px-4 py-2.5 text-gray-700">{log.admin_id || '—'}</td>
                      <td className="px-4 py-2.5">
                        <span className="inline-block bg-gray-100 text-gray-700 text-xs font-mono px-2 py-0.5 rounded">
                          {log.action}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-gray-500 text-xs max-w-xs truncate">{log.detail || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ── Deletion Requests tab ─────────────────────────────────────────── */}
      {tab === 'requests' && (
        <div>
          <div className="flex justify-end mb-4">
            <button onClick={loadDeletionRequests} className="btn-secondary" disabled={drLoading}>
              <RefreshCw className={`w-4 h-4 ${drLoading ? 'animate-spin' : ''}`} />
            </button>
          </div>

          {drLoading ? (
            <div className="space-y-2">
              {[...Array(3)].map((_, i) => (
                <div key={i} className="card p-3 animate-pulse h-12 bg-gray-100" />
              ))}
            </div>
          ) : deletionRequests.length === 0 ? (
            <div className="card p-12 text-center">
              <Shield className="w-10 h-10 text-gray-300 mx-auto mb-2" />
              <p className="text-gray-400">No deletion requests yet</p>
            </div>
          ) : (
            <div className="card overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 border-b border-gray-100">
                  <tr>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Date</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Identifier</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Type</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Convs</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Status</th>
                    <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase">Requested by</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {deletionRequests.map((r) => (
                    <tr key={r.id} className="hover:bg-gray-50">
                      <td className="px-4 py-2.5 text-gray-500 whitespace-nowrap">
                        {format(new Date(r.created_at), 'MMM d, yyyy')}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-xs text-gray-700">{r.customer_identifier}</td>
                      <td className="px-4 py-2.5 text-gray-500">{r.identifier_type}</td>
                      <td className="px-4 py-2.5 text-gray-700">{r.conversations_anonymized}</td>
                      <td className="px-4 py-2.5">
                        <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                          r.status === 'completed' ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'
                        }`}>
                          {r.status}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-gray-500 text-xs">{r.requested_by || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
