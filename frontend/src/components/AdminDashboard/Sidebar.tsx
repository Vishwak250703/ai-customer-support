import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, MessageSquare, BookOpen,
  Settings, LogOut, Bot, AlertCircle, Users, Shield,
} from 'lucide-react'
import { useAuthStore, useCan } from '../../store/useStore'
import { cn } from '../../utils/cn'

const navItems = [
  { to: '/admin', icon: LayoutDashboard, label: 'Overview', end: true },
  { to: '/admin/conversations', icon: MessageSquare, label: 'Conversations' },
  { to: '/admin/handoffs', icon: AlertCircle, label: 'Handoffs' },
  { to: '/admin/knowledge-base', icon: BookOpen, label: 'Knowledge base' },
  { to: '/admin/settings', icon: Settings, label: 'Settings', role: 'agent' },
  { to: '/admin/users', icon: Users, label: 'Users', role: 'admin' },
  { to: '/admin/gdpr', icon: Shield, label: 'GDPR', role: 'admin' },
] as const

export function Sidebar() {
  const { user, logout } = useAuthStore()
  const isAgent = useCan('agent')
  const isAdmin = useCan('admin')
  const items = navItems.filter((i) => !('role' in i) || (i.role === 'admin' ? isAdmin : isAgent))

  return (
    <aside className="md:w-60 flex-shrink-0 bg-brand-900 text-white flex flex-col md:h-screen md:sticky top-0">
      {/* Logo */}
      <div className="px-5 py-5 border-b border-white/10 hidden md:block">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 bg-brand-600 rounded-lg flex items-center justify-center">
            <Bot className="w-5 h-5 text-white" />
          </div>
          <div>
            <p className="font-bold text-sm">AI Customer Support</p>
            <p className="text-xs text-gray-300">Dashboard</p>
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-3 md:py-4 flex md:block gap-1 md:space-y-1 overflow-x-auto">
        {items.map(({ to, icon: Icon, label, ...rest }) => (
          <NavLink
            key={to}
            to={to}
            end={'end' in rest}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-3 px-3 py-2.5 whitespace-nowrap rounded-lg text-sm font-medium transition-colors',
                isActive
                  ? 'bg-brand-600 text-white'
                  : 'text-gray-300 hover:text-white hover:bg-white/10',
              )
            }
          >
            <Icon className="w-4 h-4" />
            {label}
          </NavLink>
        ))}
      </nav>

      {/* User */}
      <div className="px-4 py-2 md:py-4 border-t border-white/10">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 bg-brand-600 rounded-full flex items-center justify-center text-xs font-bold uppercase">
            {user?.full_name?.[0] || user?.email?.[0] || 'A'}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{user?.full_name || 'Admin'}</p>
            <p className="text-xs text-gray-400 truncate">{user?.email}</p>
          </div>
          <button
            onClick={logout}
            title="Log out" aria-label="Log out"
            className="p-1.5 text-gray-300 hover:text-white transition-colors"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </aside>
  )
}
