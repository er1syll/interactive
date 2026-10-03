import { useTranslation } from 'react-i18next'
import { Link, Outlet } from 'react-router'

import { LanguageSwitch } from '../components/LanguageSwitch.tsx'

export function Layout() {
  const { t } = useTranslation()

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-900/80">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between px-4">
          <Link to="/" className="flex items-center gap-2 font-semibold">
            <img src="/favicon.svg" alt="" className="h-7 w-7" />
            <span>{t('app.name')}</span>
            <span className="hidden text-sm font-normal text-slate-500 sm:inline dark:text-slate-400">
              {t('app.tagline')}
            </span>
          </Link>
          <LanguageSwitch />
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-10">
        <Outlet />
      </main>

      <footer className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
        {t('app.footer')}
      </footer>
    </div>
  )
}
