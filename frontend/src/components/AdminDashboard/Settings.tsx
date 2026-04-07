import { useEffect, useState } from 'react'
import { Save, Eye, EyeOff, RefreshCw, Lock, Plug, CheckCircle, XCircle } from 'lucide-react'
import toast from 'react-hot-toast'
import { getSettings, saveSettings, changePassword, testHelpdeskConnection } from '../../api/client'
import { AppSettings, SettingsUpdate } from '../../types'

const AI_MODELS = [
  { value: 'claude-sonnet-4-6', label: 'Claude Sonnet 4.6 (Recommended)' },
  { value: 'claude-haiku-4-5-20251001', label: 'Claude Haiku 4.5 (Faster & cheaper)' },
  { value: 'claude-opus-4-6', label: 'Claude Opus 4.6 (Most capable)' },
]

const TIMEZONES = [
  'UTC', 'US/Eastern', 'US/Central', 'US/Mountain', 'US/Pacific',
  'Europe/London', 'Europe/Paris', 'Europe/Berlin', 'Asia/Dubai',
  'Asia/Kolkata', 'Asia/Singapore', 'Asia/Tokyo', 'Australia/Sydney',
]

export function SettingsPage() {
  const [form, setForm] = useState<AppSettings | null>(null)
  const [whatsappToken, setWhatsappToken] = useState('')
  const [showToken, setShowToken] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [pwForm, setPwForm] = useState({ current: '', next: '', confirm: '' })
  const [pwSaving, setPwSaving] = useState(false)
  // Helpdesk
  const [zdApiToken, setZdApiToken] = useState('')
  const [fdApiKey, setFdApiKey] = useState('')
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<{ ok: boolean; user?: string; error?: string } | null>(null)

  // Load current settings from API
  const loadSettings = async () => {
    setLoading(true)
    try {
      const data = await getSettings()
      setForm(data)
    } catch {
      toast.error('Failed to load settings')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadSettings() }, [])

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form) return
    setSaving(true)
    try {
      const payload: SettingsUpdate = { ...form }
      if (whatsappToken.trim()) payload.whatsapp_token = whatsappToken.trim()
      if (zdApiToken.trim()) payload.zendesk_api_token = zdApiToken.trim()
      if (fdApiKey.trim()) payload.freshdesk_api_key = fdApiKey.trim()
      const updated = await saveSettings(payload)
      setForm(updated)
      setWhatsappToken('')
      setZdApiToken('')
      setFdApiKey('')
      setTestResult(null)
      toast.success('Settings saved — changes are live immediately')
    } catch {
      toast.error('Failed to save settings')
    } finally {
      setSaving(false)
    }
  }

  const set = <K extends keyof AppSettings>(key: K, value: AppSettings[K]) => {
    setForm((prev) => prev ? { ...prev, [key]: value } : prev)
  }

  const handleTestConnection = async () => {
    setTesting(true)
    setTestResult(null)
    try {
      const res = await testHelpdeskConnection()
      setTestResult(res)
    } catch {
      setTestResult({ ok: false, error: 'Request failed' })
    } finally {
      setTesting(false)
    }
  }

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault()
    if (pwForm.next !== pwForm.confirm) {
      toast.error('New passwords do not match')
      return
    }
    if (pwForm.next.length < 8) {
      toast.error('Password must be at least 8 characters')
      return
    }
    setPwSaving(true)
    try {
      await changePassword(pwForm.current, pwForm.next)
      toast.success('Password changed successfully')
      setPwForm({ current: '', next: '', confirm: '' })
    } catch (err: any) {
      toast.error(err.message || 'Failed to change password')
    } finally {
      setPwSaving(false)
    }
  }

  if (loading) {
    return (
      <div className="max-w-2xl space-y-4">
        {[...Array(3)].map((_, i) => (
          <div key={i} className="card p-5 animate-pulse">
            <div className="h-4 bg-gray-200 rounded w-1/3 mb-4" />
            <div className="space-y-3">
              <div className="h-9 bg-gray-100 rounded" />
              <div className="h-9 bg-gray-100 rounded" />
            </div>
          </div>
        ))}
      </div>
    )
  }

  if (!form) return null

  return (
    <div className="max-w-2xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-gray-900">Settings</h1>
        <button
          type="button"
          onClick={loadSettings}
          className="btn-secondary"
          disabled={loading}
        >
          <RefreshCw className="w-4 h-4" />
          Reload
        </button>
      </div>

      <form onSubmit={handleSave} className="space-y-6">

        {/* ── Business ─────────────────────────────────────────────────────── */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">Business</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Business Name
              </label>
              <input
                type="text"
                className="input-base"
                value={form.business_name}
                onChange={(e) => set('business_name', e.target.value)}
                required
              />
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Hours Open (24h)
                </label>
                <input
                  type="number"
                  min={0}
                  max={23}
                  className="input-base"
                  value={form.business_hours_start}
                  onChange={(e) => set('business_hours_start', Number(e.target.value))}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Hours Close (24h)
                </label>
                <input
                  type="number"
                  min={0}
                  max={23}
                  className="input-base"
                  value={form.business_hours_end}
                  onChange={(e) => set('business_hours_end', Number(e.target.value))}
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Timezone
              </label>
              <select
                className="input-base"
                value={form.business_timezone}
                onChange={(e) => set('business_timezone', e.target.value)}
              >
                {TIMEZONES.map((tz) => (
                  <option key={tz} value={tz}>{tz}</option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* ── AI Configuration ──────────────────────────────────────────────── */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">AI Configuration</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                AI Model
              </label>
              <select
                className="input-base"
                value={form.ai_model}
                onChange={(e) => set('ai_model', e.target.value)}
              >
                {AI_MODELS.map((m) => (
                  <option key={m.value} value={m.value}>{m.label}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Confidence Threshold — {Math.round(form.confidence_threshold * 100)}%
              </label>
              <input
                type="range"
                min={0.3}
                max={0.95}
                step={0.05}
                className="w-full accent-brand-600"
                value={form.confidence_threshold}
                onChange={(e) => set('confidence_threshold', Number(e.target.value))}
              />
              <p className="text-xs text-gray-400 mt-1">
                Below this score the bot will escalate to a human agent.
              </p>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Rate Limit (messages / minute per user)
              </label>
              <input
                type="number"
                min={5}
                max={200}
                className="input-base"
                value={form.rate_limit_per_minute}
                onChange={(e) => set('rate_limit_per_minute', Number(e.target.value))}
              />
            </div>
          </div>
        </div>

        {/* ── WhatsApp ──────────────────────────────────────────────────────── */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">WhatsApp Integration</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Access Token <span className="text-gray-400 font-normal">(leave blank to keep existing)</span>
              </label>
              <div className="relative">
                <input
                  type={showToken ? 'text' : 'password'}
                  className="input-base pr-10"
                  placeholder="EAAxxxxxxxx…"
                  value={whatsappToken}
                  onChange={(e) => setWhatsappToken(e.target.value)}
                />
                <button
                  type="button"
                  onClick={() => setShowToken(!showToken)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                >
                  {showToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Phone Number ID</label>
              <input
                type="text"
                className="input-base"
                placeholder="1234567890"
                value={form.whatsapp_phone_id}
                onChange={(e) => set('whatsapp_phone_id', e.target.value)}
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Verify Token</label>
              <input
                type="text"
                className="input-base"
                value={form.whatsapp_verify_token}
                onChange={(e) => set('whatsapp_verify_token', e.target.value)}
              />
            </div>

            <div className="bg-blue-50 rounded-lg p-3 text-sm text-blue-700 break-all">
              <span className="font-medium">Webhook URL: </span>
              <code className="font-mono">{window.location.origin}/api/v1/whatsapp/webhook</code>
            </div>
          </div>
        </div>

        {/* ── Email Alerts ──────────────────────────────────────────────────── */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">Email Alerts</h2>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Alert Email (receives handoff notifications)
            </label>
            <input
              type="email"
              className="input-base"
              placeholder="support@yourcompany.com"
              value={form.alert_email}
              onChange={(e) => set('alert_email', e.target.value)}
            />
            <p className="text-xs text-gray-400 mt-1">
              SMTP settings (host, user, password) are configured via environment variables.
            </p>
          </div>
        </div>

        {/* ── Helpdesk Integration ──────────────────────────────────────────── */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4 flex items-center gap-2">
            <Plug className="w-4 h-4" /> Helpdesk Integration
          </h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Provider</label>
              <select
                className="input-base"
                value={form.helpdesk_provider}
                onChange={(e) => set('helpdesk_provider', e.target.value)}
              >
                <option value="">None</option>
                <option value="zendesk">Zendesk</option>
                <option value="freshdesk">Freshdesk</option>
              </select>
              <p className="text-xs text-gray-400 mt-1">
                When set, every human handoff will auto-create a ticket in your helpdesk.
              </p>
            </div>

            {form.helpdesk_provider === 'zendesk' && (
              <>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Subdomain</label>
                    <input
                      type="text"
                      className="input-base"
                      placeholder="mycompany"
                      value={form.zendesk_subdomain}
                      onChange={(e) => set('zendesk_subdomain', e.target.value)}
                    />
                    <p className="text-xs text-gray-400 mt-1">mycompany.zendesk.com</p>
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Agent Email</label>
                    <input
                      type="email"
                      className="input-base"
                      placeholder="agent@company.com"
                      value={form.zendesk_email}
                      onChange={(e) => set('zendesk_email', e.target.value)}
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    API Token <span className="text-gray-400 font-normal">(leave blank to keep existing)</span>
                  </label>
                  <input
                    type="password"
                    className="input-base"
                    placeholder="API token from Admin → Apps & Integrations"
                    value={zdApiToken}
                    onChange={(e) => setZdApiToken(e.target.value)}
                  />
                </div>
              </>
            )}

            {form.helpdesk_provider === 'freshdesk' && (
              <>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Domain</label>
                  <input
                    type="text"
                    className="input-base"
                    placeholder="mycompany"
                    value={form.freshdesk_domain}
                    onChange={(e) => set('freshdesk_domain', e.target.value)}
                  />
                  <p className="text-xs text-gray-400 mt-1">mycompany.freshdesk.com</p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    API Key <span className="text-gray-400 font-normal">(leave blank to keep existing)</span>
                  </label>
                  <input
                    type="password"
                    className="input-base"
                    placeholder="API key from Profile Settings"
                    value={fdApiKey}
                    onChange={(e) => setFdApiKey(e.target.value)}
                  />
                </div>
              </>
            )}

            {form.helpdesk_provider && (
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleTestConnection}
                  className="btn-secondary"
                  disabled={testing}
                >
                  {testing ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Plug className="w-4 h-4" />}
                  {testing ? 'Testing…' : 'Test Connection'}
                </button>
                {testResult && (
                  <span className={`flex items-center gap-1.5 text-sm font-medium ${testResult.ok ? 'text-green-600' : 'text-red-600'}`}>
                    {testResult.ok
                      ? <><CheckCircle className="w-4 h-4" /> Connected as {testResult.user}</>
                      : <><XCircle className="w-4 h-4" /> {testResult.error}</>}
                  </span>
                )}
              </div>
            )}
          </div>
        </div>

        <button type="submit" className="btn-primary" disabled={saving}>
          {saving ? (
            <RefreshCw className="w-4 h-4 animate-spin" />
          ) : (
            <Save className="w-4 h-4" />
          )}
          {saving ? 'Saving…' : 'Save Settings'}
        </button>
      </form>

      {/* ── Change Password ───────────────────────────────────────────────── */}
      <form onSubmit={handlePasswordChange} className="card p-5 mt-6">
        <h2 className="font-semibold text-gray-800 mb-4 flex items-center gap-2">
          <Lock className="w-4 h-4" /> Change Password
        </h2>
        <div className="space-y-3">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Current Password</label>
            <input
              type="password"
              className="input-base"
              required
              value={pwForm.current}
              onChange={(e) => setPwForm((f) => ({ ...f, current: e.target.value }))}
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">New Password</label>
            <input
              type="password"
              className="input-base"
              required
              minLength={8}
              value={pwForm.next}
              onChange={(e) => setPwForm((f) => ({ ...f, next: e.target.value }))}
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Confirm New Password</label>
            <input
              type="password"
              className="input-base"
              required
              value={pwForm.confirm}
              onChange={(e) => setPwForm((f) => ({ ...f, confirm: e.target.value }))}
            />
          </div>
          <button type="submit" className="btn-primary" disabled={pwSaving}>
            {pwSaving ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Lock className="w-4 h-4" />}
            {pwSaving ? 'Changing…' : 'Change Password'}
          </button>
        </div>
      </form>
    </div>
  )
}
