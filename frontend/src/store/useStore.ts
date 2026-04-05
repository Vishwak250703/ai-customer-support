import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { Message } from '../types'

// ── Chat store ────────────────────────────────────────────────────────────────

interface ChatState {
  sessionId: string | null
  messages: Message[]
  isTyping: boolean
  isHandoff: boolean
  streamingId: string | null       // ID of the message currently being streamed

  setSessionId: (id: string) => void
  addMessage: (msg: Message) => void
  setTyping: (v: boolean) => void
  setHandoff: (v: boolean) => void
  clearMessages: () => void

  // Streaming actions
  startStreaming: (id: string) => void
  appendToken: (token: string) => void
  finalizeStream: (metadata: Partial<Message>) => void
}

export const useChatStore = create<ChatState>()((set) => ({
  sessionId: null,
  messages: [],
  isTyping: false,
  isHandoff: false,
  streamingId: null,

  setSessionId: (id) => set({ sessionId: id }),
  addMessage: (msg) => set((s) => ({ messages: [...s.messages, msg] })),
  setTyping: (v) => set({ isTyping: v }),
  setHandoff: (v) => set({ isHandoff: v }),
  clearMessages: () => set({ messages: [], isHandoff: false, streamingId: null }),

  // Creates a new empty assistant message and marks it as streaming
  startStreaming: (id) =>
    set((s) => ({
      isTyping: false,
      streamingId: id,
      messages: [
        ...s.messages,
        {
          id,
          role: 'assistant' as const,
          content: '',
          created_at: new Date().toISOString(),
        },
      ],
    })),

  // Appends a token to the currently streaming message
  appendToken: (token) =>
    set((s) => {
      if (!s.streamingId) return s
      return {
        messages: s.messages.map((m) =>
          m.id === s.streamingId ? { ...m, content: m.content + token } : m
        ),
      }
    }),

  // Finalises the streaming message with full metadata
  finalizeStream: (metadata) =>
    set((s) => {
      if (!s.streamingId) return { ...s, streamingId: null }
      return {
        streamingId: null,
        messages: s.messages.map((m) =>
          m.id === s.streamingId ? { ...m, ...metadata } : m
        ),
      }
    }),
}))

// ── Auth store ────────────────────────────────────────────────────────────────

interface AuthState {
  token: string | null
  user: { email: string; role: string; full_name: string } | null
  setToken: (token: string) => void
  setUser: (user: AuthState['user']) => void
  logout: () => void
}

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
