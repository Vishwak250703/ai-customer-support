import { Routes, Route, Navigate } from 'react-router-dom'
import { ChatPage } from './pages/ChatPage'
import { LoginPage } from './pages/LoginPage'
import { AdminPage } from './pages/AdminPage'

export default function App() {
  return (
    <Routes>
      {/* Public chat demo */}
      <Route path="/" element={<ChatPage />} />

      {/* Admin auth */}
      <Route path="/admin/login" element={<LoginPage />} />

      {/* Admin panel (nested routes handled inside AdminPage) */}
      <Route path="/admin/*" element={<AdminPage />} />

      {/* Catch-all */}
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  )
}
