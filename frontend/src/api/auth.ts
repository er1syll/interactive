import { useAuthStore } from '../stores/authStore.ts'
import { api } from './client.ts'
import type { TokenOut } from './types.ts'

export async function login(email: string, password: string): Promise<TokenOut> {
  const session = await api<TokenOut>('/api/auth/login', {
    method: 'POST',
    body: { email, password },
    auth: false,
  })
  useAuthStore.getState().signIn(session)
  return session
}

export async function logout(): Promise<void> {
  try {
    await api<void>('/api/auth/logout', { method: 'POST', auth: false })
  } finally {
    useAuthStore.getState().signOut()
  }
}

/** Only same-site paths are allowed after login (no open redirects). */
export function safeNext(next: string | null): string | null {
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.startsWith('/\\')) {
    return null
  }
  return next.startsWith('/login') ? null : next
}

export function homeFor(role: string | undefined): string {
  return role === 'student' ? '/dashboard' : '/t/assignments'
}
