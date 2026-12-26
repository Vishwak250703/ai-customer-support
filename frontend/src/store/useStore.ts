import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export interface SessionUser { email: string; role: 'viewer' | 'agent' | 'admin'; full_name: string }

interface AuthState {
  token: string | null
  user: SessionUser | null
  setToken: (token: string) => void
  setUser: (user: SessionUser) => void
  logout: () => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      setToken: (token) => set({ token }),
      setUser: (user) => set({ user }),
      logout: () => set({ token: null, user: null }),
    }),
    { name: 'auth-store' },
  ),
)

const RANK = { viewer: 0, agent: 1, admin: 2 }

/** Hides buttons that would only return 403. The server checks the role on every request. */
export function useCan(role: keyof typeof RANK) {
  const user = useAuthStore((s) => s.user)
  return RANK[user?.role ?? 'viewer'] >= RANK[role]
}
