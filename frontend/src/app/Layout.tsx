import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, useMatches, useNavigate } from 'react-router'

import { homeFor, logout } from '../api/auth.ts'
import { LanguageSwitch } from '../components/LanguageSwitch.tsx'
import { useAuthStore } from '../stores/authStore.ts'

function navClass({ isActive }: { isActive: boolean }): string {
  return [
    'rounded-md px-3 py-1.5 text-sm font-medium transition',
    isActive
      ? 'bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-white'
      : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white',
  ].join(' ')
}

export function Layout() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [signingOut, setSigningOut] = useState(false)
  const wide = useMatches().some((m) => (m.handle as { wide?: boolean } | undefined)?.wide)

  async function signOut() {
    setSigningOut(true)
    try {
      await logout()
    } finally {
      queryClient.clear() // nothing of this user's data stays in memory
      navigate('/login', { replace: true })
    }
  }

  const isStudent = user?.role === 'student'

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-900/80">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
          <Link to={homeFor(user?.role)} className="flex items-center gap-2 font-semibold">
            <img src="/favicon.svg" alt="" className="h-7 w-7" />
            <span>{t('app.name')}</span>
          </Link>
          <nav className="flex items-center gap-1" aria-label={t('nav.label')}>
            {isStudent ? (
              <NavLink to="/dashboard" className={navClass}>
                {t('nav.myLabs')}
              </NavLink>
            ) : (
              <>
                <NavLink to="/t/assignments" className={navClass}>
                  {t('nav.assignments')}
                </NavLink>
                <NavLink to="/t/materials" className={navClass}>
                  {t('nav.materials')}
                </NavLink>
              </>
            )}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <LanguageSwitch />
            {user && (
              <div className="flex items-center gap-3 border-l border-slate-200 pl-3 dark:border-slate-700">
                <div className="hidden text-right leading-tight sm:block">
                  <div className="text-sm font-medium">{user.full_name}</div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">
                    {t(`roles.${user.role}`)}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => void signOut()}
                  disabled={signingOut}
                  className="rounded-md px-2 py-1 text-sm text-slate-600 hover:bg-slate-100 hover:text-slate-900 disabled:opacity-50 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
                >
                  {t('nav.signOut')}
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className={`mx-auto w-full flex-1 px-4 py-8 ${wide ? 'max-w-[1440px]' : 'max-w-6xl'}`}>
        <Outlet />
      </main>

      <footer className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
        {t('app.footer')}
      </footer>
    </div>
  )
}
