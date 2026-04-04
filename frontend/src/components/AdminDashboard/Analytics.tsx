import { useEffect, useState } from 'react'
import {
  LineChart, Line, BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from 'recharts'
import { TrendingUp, MessageSquare, AlertTriangle, ThumbsUp } from 'lucide-react'
import { getAnalytics } from '../../api/client'
import { Analytics } from '../../types'
import toast from 'react-hot-toast'

const COLORS = ['#6172f3', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4']

interface StatCardProps {
  label: string
  value: string | number
  icon: React.ReactNode
  trend?: string
  color?: string
}

function StatCard({ label, value, icon, trend, color = 'brand' }: StatCardProps) {
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm text-gray-500 mb-1">{label}</p>
          <p className="text-2xl font-bold text-gray-900">{value}</p>
          {trend && <p className="text-xs text-gray-400 mt-1">{trend}</p>}
        </div>
        <div className={`w-10 h-10 bg-${color}-100 rounded-lg flex items-center justify-center`}>
          {icon}
        </div>
      </div>
    </div>
  )
}

export function AnalyticsView() {
  const [data, setData] = useState<Analytics | null>(null)
  const [days, setDays] = useState(30)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    getAnalytics(days)
      .then(setData)
      .catch(() => toast.error('Failed to load analytics'))
      .finally(() => setLoading(false))
  }, [days])

  if (loading) {
    return (
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="card p-5 animate-pulse">
            <div className="h-4 bg-gray-200 rounded w-2/3 mb-3" />
            <div className="h-8 bg-gray-100 rounded w-1/2" />
          </div>
        ))}
      </div>
    )
  }

  if (!data) return null

  const sentimentPct = Math.round(((data.avg_sentiment + 1) / 2) * 100)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold text-gray-900">Analytics</h1>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="input-base w-36"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
          <option value={365}>Last year</option>
        </select>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Total Conversations"
          value={data.total_conversations.toLocaleString()}
          icon={<MessageSquare className="w-5 h-5 text-brand-600" />}
          trend={`${data.active_conversations} active`}
        />
        <StatCard
          label="Total Messages"
          value={data.total_messages.toLocaleString()}
          icon={<TrendingUp className="w-5 h-5 text-green-600" />}
          color="green"
        />
        <StatCard
          label="Handoff Rate"
          value={`${Math.round(data.handoff_rate * 100)}%`}
          icon={<AlertTriangle className="w-5 h-5 text-amber-600" />}
          trend={`${data.escalated_conversations} escalated`}
          color="amber"
        />
        <StatCard
          label="Avg. Sentiment"
          value={`${sentimentPct}%`}
          icon={<ThumbsUp className="w-5 h-5 text-purple-600" />}
          trend="positive score"
          color="purple"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Conversations by day */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">Conversations over time</h2>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={data.conversations_by_day}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(v) => v.slice(5)} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Line type="monotone" dataKey="count" stroke="#6172f3" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>

        {/* Intent breakdown */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">Intent breakdown</h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={data.top_intents} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis type="number" tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="intent" tick={{ fontSize: 11 }} width={90} />
              <Tooltip />
              <Bar dataKey="count" fill="#6172f3" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Status breakdown */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">Status breakdown</h2>
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie
                data={[
                  { name: 'Active', value: data.active_conversations },
                  { name: 'Resolved', value: data.resolved_conversations },
                  { name: 'Escalated', value: data.escalated_conversations },
                ]}
                cx="50%"
                cy="50%"
                innerRadius={50}
                outerRadius={80}
                dataKey="value"
                label={({ name, value }) => `${name}: ${value}`}
              >
                {['#10b981', '#6172f3', '#f59e0b'].map((color, i) => (
                  <Cell key={i} fill={color} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>

        {/* Channel breakdown */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">Channel breakdown</h2>
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie
                data={Object.entries(data.channel_breakdown).map(([name, value]) => ({ name, value }))}
                cx="50%"
                cy="50%"
                innerRadius={50}
                outerRadius={80}
                dataKey="value"
                label={({ name, value }) => `${name}: ${value}`}
              >
                {Object.keys(data.channel_breakdown).map((_, i) => (
                  <Cell key={i} fill={COLORS[i % COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}
