import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { Message } from '../types'

interface ChatState {
  sessionId: string | null
  messages: Message[]
  isTyping: boolean
  isHandoff: boolean
  setSessionId: (id: string) => void
  addMessage: (msg: Message) => void
  setTyping: (v: boolean) => void
  setHandoff: (v: boolean) => void
  clearMessages: () => void
}

interface AuthState {
  token: string | null
  user: { email: string; role: string; full_name: string } | null
  setToken: (token: string) => void
  setUser: (user: AuthState['user']) => void
  logout: () => void
}

export const useChatStore = create<ChatState>()((set) => ({
  sessionId: null,
  messages: [],
  isTyping: false,
  isHandoff: false,
  setSessionId: (id) => set({ sessionId: id }),
  addMessage: (msg) => set((s) => ({ messages: [...s.messages, msg] })),
  setTyping: (v) => set({ isTyping: v }),
  setHandoff: (v) => set({ isHandoff: v }),
  clearMessages: () => set({ messages: [], isHandoff: false }),
}))

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      setToken: (token) => {
        localStorage.setItem('admin_token', token)
        set({ token })
      },
      setUser: (user) => set({ user }),
      logout: () => {
        localStorage.removeItem('admin_token')
        set({ token: null, user: null })
      },
    }),
    { name: 'auth-store', partialize: (s) => ({ token: s.token, user: s.user }) },
  ),
)
