import { useEffect } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'

import { homeFor } from '../api/auth.ts'
import { refreshSession } from '../api/client.ts'
import type { Role } from '../api/types.ts'
import { FullPageSpinner } from '../components/ui/Feedback.tsx'
import { useAuthStore } from '../stores/authStore.ts'

/** Top of the app: on first load, restore the session from the refresh cookie. */
export function Root() {
  const status = useAuthStore((s) => s.status)
  useEffect(() => {
    if (status === 'unknown') void refreshSession()
  }, [status])
  return <Outlet />
}

/** Signed-in users only; others go to /login and come back afterwards. */
export function RequireAuth() {
  const status = useAuthStore((s) => s.status)
  const location = useLocation()
  if (status === 'unknown') return <FullPageSpinner />
  if (status === 'anonymous') {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  return <Outlet />
}

/** Pages for some roles only; anyone else is sent to their own home page. */
export function RequireRole({ roles }: { roles: Role[] }) {
  const role = useAuthStore((s) => s.user?.role)
  if (!role || !roles.includes(role)) return <Navigate to="/" replace />
  return <Outlet />
}

export function RoleHome() {
  const role = useAuthStore((s) => s.user?.role)
  return <Navigate to={homeFor(role)} replace />
}
