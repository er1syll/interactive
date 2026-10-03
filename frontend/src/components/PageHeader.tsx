import type { ReactNode } from 'react'
import { Link } from 'react-router'

export function PageHeader({
  title,
  subtitle,
  back,
  actions,
}: {
  title: ReactNode
  subtitle?: ReactNode
  back?: { to: string; label: string }
  actions?: ReactNode
}) {
  return (
    <header className="mb-8">
      {back && (
        <Link
          to={back.to}
          className="mb-3 inline-block text-sm text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
        >
          ← {back.label}
        </Link>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
          {subtitle && <div className="mt-1 text-slate-600 dark:text-slate-400">{subtitle}</div>}
        </div>
        {actions}
      </div>
    </header>
  )
}
