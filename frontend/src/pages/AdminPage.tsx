import { useEffect } from 'react'
import { Routes, Route, Navigate, useNavigate } from 'react-router-dom'
import { Sidebar } from '../components/AdminDashboard/Sidebar'
import { Dashboard } from '../components/AdminDashboard'
import { ConversationList } from '../components/AdminDashboard/ConversationList'
import { ConversationDetail } from '../components/AdminDashboard/ConversationDetail'
import { AnalyticsView } from '../components/AdminDashboard/Analytics'
import { KnowledgeBaseEditor } from '../components/AdminDashboard/KnowledgeBaseEditor'
import { SettingsPage } from '../components/AdminDashboard/Settings'
import { HandoffsPage } from '../components/AdminDashboard/HandoffsPage'
import { UsersPage } from '../components/AdminDashboard/UsersPage'
import { GDPRPage } from '../components/AdminDashboard/GDPRPage'
import { useAuthStore } from '../store/useStore'

export function AdminPage() {
  const { token } = useAuthStore()
  const navigate = useNavigate()

  useEffect(() => {
    if (!token) navigate('/admin/login')
  }, [token, navigate])

  if (!token) return null

  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="flex-1 p-8 overflow-y-auto bg-gray-50">
        <div className="max-w-6xl mx-auto">
          <Routes>
            <Route index element={<Dashboard />} />
            <Route path="conversations" element={<ConversationList />} />
            <Route path="conversations/:id" element={<ConversationDetail />} />
            <Route path="handoffs" element={<HandoffsPage />} />
            <Route path="analytics" element={<AnalyticsView />} />
            <Route path="knowledge-base" element={<KnowledgeBaseEditor />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="users" element={<UsersPage />} />
            <Route path="gdpr" element={<GDPRPage />} />
            <Route path="*" element={<Navigate to="/admin" />} />
          </Routes>
        </div>
      </main>
    </div>
  )
}
