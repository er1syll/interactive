import { create } from 'zustand'

import type { Me, TokenOut } from '../api/types.ts'

/**
 * Who is signed in. The access token lives only in memory; the refresh token is
 * an httpOnly cookie the page can't read, so a reload asks /api/auth/refresh.
 */
export type AuthStatus = 'unknown' | 'authenticated' | 'anonymous'

interface AuthState {
  status: AuthStatus
  token: string | null
  user: Me | null
  signIn: (session: TokenOut) => void
  signOut: () => void
}

export const useAuthStore = create<AuthState>()((set) => ({
  status: 'unknown',
  token: null,
  user: null,
  signIn: (session) =>
    set({ status: 'authenticated', token: session.access_token, user: session.user }),
  signOut: () => set({ status: 'anonymous', token: null, user: null }),
}))
