import { useState, FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bot, Eye, EyeOff, Lock } from 'lucide-react'
import { login, demoLogin, getMe } from '../api/client'
import { useAuthStore } from '../store/useStore'
import toast from 'react-hot-toast'

export function LoginPage() {
  const navigate = useNavigate()
  const { setToken, setUser } = useAuthStore()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPwd, setShowPwd] = useState(false)
  const [loading, setLoading] = useState(false)

  const signIn = async (getToken: () => Promise<{ access_token: string }>) => {
    setLoading(true)
    try {
      const { access_token } = await getToken()
      setToken(access_token)
      const me = await getMe()
      setUser(me)
      navigate('/admin')
    } catch (e) {
      toast.error(e instanceof Error ? e.message : 'Sign-in failed')
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    signIn(() => login(email, password))
  }

  return (
    <div className="min-h-screen bg-brand-50 flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <div className="w-14 h-14 bg-brand-600 rounded-2xl flex items-center justify-center mx-auto mb-4 shadow-lg">
            <Bot className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-2xl font-bold text-gray-900">AI Customer Support</h1>
          <p className="text-gray-500 mt-1">Sign in to the dashboard</p>
        </div>

        <form onSubmit={handleSubmit} className="card p-8 space-y-4 shadow-xl">
          <div>
            <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-1.5">Email</label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="input-base"
              placeholder="admin@example.com"
              required
              autoFocus
            />
          </div>
          <div>
            <label htmlFor="password" className="block text-sm font-medium text-gray-700 mb-1.5">Password</label>
            <div className="relative">
              <input
                id="password"
                type={showPwd ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="input-base pr-10"
                placeholder="••••••••"
                required
              />
              <button
                type="button"
                onClick={() => setShowPwd(!showPwd)}
                aria-label={showPwd ? 'Hide password' : 'Show password'}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
              >
                {showPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>
          <button
            type="submit"
            disabled={loading}
            className="btn-primary w-full justify-center py-2.5"
          >
            <Lock className="w-4 h-4" />
            {loading ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <button type="button" disabled={loading} onClick={() => signIn(demoLogin)}
                className="btn-secondary w-full justify-center py-2.5 mt-4">
          Look around without an account
        </button>
        <p className="text-center text-sm text-gray-500 mt-2">
          Read-only, with sample conversations
        </p>
      </div>
    </div>
  )
}
