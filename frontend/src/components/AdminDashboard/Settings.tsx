import { FormEvent, ReactNode, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { changePassword, getAlertChannels, getSettings, saveSettings, testAlertChannel } from '../../api/client'
import { useCan } from '../../store/useStore'
import { AlertChannel, AppSettings } from '../../types'

const TIMEZONES = ['Europe/Berlin', 'Europe/Vienna', 'Europe/Zurich', 'Europe/London', 'UTC']
const HOW: Record<string, string> = {
  slack: 'Set SLACK_WEBHOOK_URL',
  email: 'Set ALERT_EMAIL and either RESEND_API_KEY or SMTP_HOST, SMTP_USER and SMTP_PASS',
  helpdesk: 'Set HELPDESK_PROVIDER and the Zendesk or Freshdesk keys',
}

export function SettingsPage() {
  const isAdmin = useCan('admin')
  const [form, setForm] = useState<AppSettings | null>(null)
  const [channels, setChannels] = useState<AlertChannel[]>([])
  const [pw, setPw] = useState({ current: '', next: '' })

  useEffect(() => {
    Promise.all([getSettings(), getAlertChannels()])
      .then(([s, c]) => { setForm(s); setChannels(c) })
      .catch(() => toast.error('Settings could not be loaded'))
  }, [])
  if (!form) return <p className="text-gray-500">Loading…</p>

  const run = async (action: () => Promise<unknown>, done: string) => {
    try { await action(); toast.success(done) } catch (e) { toast.error(e instanceof Error ? e.message : 'That did not work') }
  }
  const save = (e: FormEvent) => {
    e.preventDefault()
    const { alert_email, ...rest } = form
    run(() => saveSettings(alert_email ? form : rest), 'Settings saved')
  }
  const number = (key: 'business_hours_start' | 'business_hours_end' | 'rate_limit_per_minute', min: number, max: number) => (
    <input id={key} type="number" min={min} max={max} className="input-base" disabled={!isAdmin} value={form[key]}
           onChange={(e) => setForm({ ...form, [key]: Number(e.target.value) })} />
  )

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-xl font-bold text-gray-900">Settings</h1>
      <form onSubmit={save} className="card p-5 space-y-4">
        <h2 className="font-semibold text-gray-900">Shop</h2>
        <Field id="business_name" label="Shop name">
          <input id="business_name" className="input-base" required disabled={!isAdmin} value={form.business_name}
                 onChange={(e) => setForm({ ...form, business_name: e.target.value })} />
        </Field>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Field id="business_hours_start" label="Team available from">{number('business_hours_start', 0, 23)}</Field>
          <Field id="business_hours_end" label="until">{number('business_hours_end', 1, 24)}</Field>
          <Field id="tz" label="Time zone">
            <select id="tz" className="input-base" disabled={!isAdmin} value={form.business_timezone} onChange={(e) => setForm({ ...form, business_timezone: e.target.value })}>
              {[...new Set([form.business_timezone, ...TIMEZONES])].map((t) => <option key={t}>{t}</option>)}
            </select>
          </Field>
        </div>
        <Field id="alert_email" label="Send handoffs to this email address">
          <input id="alert_email" type="email" className="input-base" disabled={!isAdmin} value={form.alert_email}
                 onChange={(e) => setForm({ ...form, alert_email: e.target.value })} />
        </Field>
        <Field id="rate_limit_per_minute" label="Messages per visitor and minute">{number('rate_limit_per_minute', 1, 200)}</Field>
        {isAdmin && <button className="btn-primary">Save settings</button>}
      </form>

      <section className="card p-5">
        <h2 className="font-semibold text-gray-900">Alerts to your team</h2>
        <p className="text-sm text-gray-600 mt-0.5 mb-3">Keys are set on the server, not here, so nobody can read them in the dashboard.</p>
        <ul className="divide-y divide-gray-100 text-sm">
          {channels.map((c) => (
            <li key={c.name} className="py-2.5 flex items-center justify-between gap-4">
              <span><b className="capitalize font-medium">{c.name}</b><span className="block text-gray-600">{c.configured ? 'Connected' : HOW[c.name] ?? 'Not connected'}</span></span>
              {c.configured && isAdmin && <button className="btn-secondary" onClick={() => run(() => testAlertChannel(c.name), 'Test alert sent')}>Send test alert</button>}
            </li>
          ))}
        </ul>
      </section>

      <form className="card p-5 space-y-4" onSubmit={(e) => { e.preventDefault(); run(() => changePassword(pw.current, pw.next), 'Password changed').then(() => setPw({ current: '', next: '' })) }}>
        <h2 className="font-semibold text-gray-900">Change your password</h2>
        <Field id="cur" label="Current password"><input id="cur" type="password" autoComplete="current-password" required className="input-base" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></Field>
        <Field id="new" label="New password (at least 10 characters)"><input id="new" type="password" autoComplete="new-password" required minLength={10} className="input-base" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} /></Field>
        <button className="btn-secondary">Change password</button>
      </form>
    </div>
  )
}

function Field({ id, label, children }: { id: string; label: string; children: ReactNode }) {
  return <div><label htmlFor={id} className="block text-sm font-medium text-gray-700 mb-1">{label}</label>{children}</div>
}
