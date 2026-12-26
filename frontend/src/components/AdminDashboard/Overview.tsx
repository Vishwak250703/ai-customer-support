import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getMetrics } from '../../api/client'
import { Metrics } from '../../types'

const SERIES = [
  { key: 'solved', label: 'Solved by the bot', color: '#257de0' },
  { key: 'escalated', label: 'Handed to a person', color: '#f47230' },
  { key: 'open', label: 'Open', color: '#c3cbc6' },
] as const

const NAMES: Record<string, string> = {
  no_answer: "Bot didn't know the answer", needs_human: 'Needs a staff action', customer_request: 'Asked for a person',
  angry_customer: 'Angry customer', safety: 'Safety issue', legal: 'Legal matter', privacy_request: 'Privacy request',
  billing_problem: 'Billing problem', order_status: 'Order status', greeting: 'Greeting only', unknown: 'Not in the FAQ',
}
const nice = (name: string) => NAMES[name] ?? (name.charAt(0).toUpperCase() + name.slice(1)).replace(/_/g, ' ')
const seconds = (ms: number | null) => (ms == null ? '–' : ms < 100 ? 'under 0.1 s' : `${(ms / 1000).toFixed(1)} s`)
const day = (iso: string) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })

export function Overview() {
  const [data, setData] = useState<Metrics | null>(null)
  const [days, setDays] = useState(30)
  const [sample, setSample] = useState(true)

  useEffect(() => {
    getMetrics(days, sample).then(setData).catch(() => toast.error('Metrics could not be loaded'))
  }, [days, sample])

  if (!data) return <p className="text-gray-500">Loading metrics…</p>

  const saved = data.minutes_saved >= 60 ? `${(data.minutes_saved / 60).toFixed(1)} h` : `${data.minutes_saved} min`
  const rated = data.ratings.up + data.ratings.down

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-gray-900">Overview</h1>
        <div className="flex flex-wrap items-center gap-4">
          {(data.sample_conversations > 0 || !sample) && (
            <label className="flex items-center gap-2 text-sm text-gray-700">
              <input type="checkbox" checked={sample} onChange={(e) => setSample(e.target.checked)} className="accent-brand-600 w-4 h-4" />
              Include sample data
            </label>
          )}
          <select aria-label="Time range" value={days} onChange={(e) => setDays(Number(e.target.value))} className="input-base !w-40">
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
        </div>
      </div>

      {data.sample_conversations > 0 && (
        <p className="text-sm bg-amber-50 border border-amber-200 text-amber-900 rounded-lg px-4 py-2.5">
          {data.sample_conversations} of these {data.total} conversations are made-up sample data, including their response times.
        </p>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Tile label="Solved by the bot" value={data.solve_rate == null ? '–' : `${Math.round(data.solve_rate * 100)}%`}
              note={`${data.solved} solved, ${data.escalated} handed over`} />
        <Tile label="Time to first answer" value={seconds(data.response_ms_p50)} note={`95% are faster than ${seconds(data.response_ms_p95)}`} />
        <Tile label="Staff time saved" value={saved} note={`Assumes ${data.minutes_per_ticket} min per solved chat`} />
        <Tile label="Rated helpful" value={rated ? `${Math.round((data.ratings.up / rated) * 100)}%` : '–'} note={`${rated} ratings`} />
      </div>

      <DailyChart data={data} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="card p-5">
          <h2 className="font-semibold text-gray-900">Questions the bot couldn't answer</h2>
          <p className="text-sm text-gray-600 mt-0.5 mb-3">
            Add these to the <Link to="/admin/knowledge-base" className="underline">knowledge base</Link> to solve more chats.
          </p>
          {data.unanswered.length === 0 ? <p className="text-sm text-gray-500">None in this period.</p> : (
            <ul className="divide-y divide-gray-100">
              {data.unanswered.map((u) => (
                <li key={u.question} className="py-2 flex justify-between gap-4 text-sm text-gray-800">
                  <span>{u.question}</span><span className="text-gray-500 tabular-nums">{u.count}×</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <Bars title="Why chats go to a person" rows={data.reasons} empty="No handoffs in this period." />
        <Bars title="What customers ask about" rows={data.topics.slice(0, 8)} empty="No conversations in this period." />
        <section className="card p-5 text-sm text-gray-700">
          <h2 className="font-semibold text-gray-900 text-base mb-3">How to read this</h2>
          <dl className="space-y-2">
            <Def term="Solved">The bot answered, nobody had to step in, and the last rating wasn't "No". Customers who leave without a rating count as solved.</Def>
            <Def term="Handed over">At least one handoff, even if your team has closed it since.</Def>
            <Def term="Open">Only a greeting, a refusal, or an order lookup the customer didn't finish.</Def>
            <Def term="AI model">
              {data.llm.provider === 'none' ? 'None. Questions are answered from the FAQ.'
                : `${data.llm.models[0]}. ${data.llm.requests_today} of ${data.llm.daily_limit} requests used today.`}
            </Def>
          </dl>
        </section>
      </div>
    </div>
  )
}

function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="card p-4">
      <p className="text-sm text-gray-600">{label}</p>
      <p className="text-3xl font-semibold text-gray-900 mt-1">{value}</p>
      <p className="text-xs text-gray-500 mt-1">{note}</p>
    </div>
  )
}

function Def({ term, children }: { term: string; children: React.ReactNode }) {
  return <div><dt className="font-medium text-gray-900 inline">{term}: </dt><dd className="inline">{children}</dd></div>
}

function DailyChart({ data }: { data: Metrics }) {
  const [active, setActive] = useState<number | null>(null)
  const [table, setTable] = useState(false)
  const rows = data.by_day
  const max = Math.max(4, ...rows.map((r) => r.solved + r.escalated + r.open))
  const top = Math.ceil(max / 4) * 4
  const every = Math.ceil(rows.length / 7)
  const hovered = active == null ? null : rows[active]

  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <h2 className="font-semibold text-gray-900">Conversations per day</h2>
        <button type="button" onClick={() => setTable(!table)} className="text-sm underline text-gray-700">{table ? 'Show chart' : 'Show table'}</button>
      </div>
      {table ? (
        <div className="max-h-72 overflow-y-auto">
          <table className="w-full text-sm text-left tabular-nums">
            <thead><tr className="text-gray-600"><th className="py-1 font-medium">Day</th>{SERIES.map((s) => <th key={s.key} className="font-medium">{s.label}</th>)}</tr></thead>
            <tbody>{[...rows].reverse().map((r) => <tr key={r.date} className="border-t border-gray-100"><td className="py-1">{day(r.date)}</td>{SERIES.map((s) => <td key={s.key}>{r[s.key]}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm text-gray-700 mb-3 min-h-[1.5rem]">
            {SERIES.map((s) => (
              <span key={s.key} className="flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-sm" style={{ background: s.color }} />{s.label}
                {hovered && <b className="tabular-nums font-semibold">{hovered[s.key]}</b>}
              </span>
            ))}
            {hovered && <span className="text-gray-500">{day(hovered.date)}</span>}
          </div>
          <div className="flex gap-2">
            <div className="flex flex-col justify-between h-44 text-xs text-gray-500 tabular-nums text-right w-5 -my-2">
              <span>{top}</span><span>{top / 2}</span><span>0</span>
            </div>
            <div className="flex-1 min-w-0">
              <div className="relative h-44" onMouseLeave={() => setActive(null)}>
                {[0, 50].map((p) => <div key={p} className="absolute inset-x-0 border-t border-gray-100" style={{ top: `${p}%` }} />)}
                <div className="absolute inset-0 flex border-b border-gray-300">
                  {rows.map((r, i) => (
                    <button key={r.date} type="button" onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}
                            aria-label={`${day(r.date)}: ${r.solved} solved, ${r.escalated} handed over, ${r.open} open`}
                            className={`flex-1 h-full flex flex-col-reverse items-center gap-[2px] focus:outline-none ${active === i ? 'bg-gray-100' : ''}`}>
                      {SERIES.map((s) => r[s.key] > 0 && (
                        <span key={s.key} className="w-[70%] max-w-[22px] last:rounded-t" style={{ background: s.color, height: `calc(${(r[s.key] / top) * 100}% - 2px)` }} />
                      ))}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex text-xs text-gray-500 mt-1.5">
                {rows.map((r, i) => <span key={r.date} className="flex-1 min-w-0 flex justify-center"><span className="whitespace-nowrap">{(rows.length - 1 - i) % every === 0 ? day(r.date) : ''}</span></span>)}
              </div>
            </div>
          </div>
        </>
      )}
    </section>
  )
}

function Bars({ title, rows, empty }: { title: string; rows: { name: string; count: number }[]; empty: string }) {
  const max = Math.max(1, ...rows.map((r) => r.count))
  return (
    <section className="card p-5">
      <h2 className="font-semibold text-gray-900 mb-3">{title}</h2>
      {rows.length === 0 ? <p className="text-sm text-gray-500">{empty}</p> : (
        <ul className="space-y-2">
          {rows.map((r) => (
            <li key={r.name} className="grid grid-cols-[11rem_1fr_2rem] items-center gap-3 text-sm">
              <span className="text-gray-800">{nice(r.name)}</span>
              <span className="h-3 rounded-r" style={{ width: `${(r.count / max) * 100}%`, background: '#257de0' }} />
              <span className="text-right text-gray-700 tabular-nums">{r.count}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
