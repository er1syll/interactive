import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../../api/client.ts'
import { useHealth } from '../../api/queries.ts'

type Tone = 'ok' | 'warn' | 'error' | 'idle'

const DOT: Record<Tone, string> = {
  ok: 'bg-emerald-500',
  warn: 'bg-amber-500',
  error: 'bg-red-500',
  idle: 'bg-slate-400 animate-pulse',
}

export function SystemStatus() {
  const { t } = useTranslation()
  const { data, error, isPending, isFetching, refetch } = useHealth()

  // After a failed refetch TanStack Query still holds the last good `data`,
  // so the error has to win over it.
  const dbDown = error instanceof ApiError && error.status === 503
  const healthy = !error && data !== undefined
  const tone: Tone = isPending ? 'idle' : healthy ? 'ok' : dbDown ? 'warn' : 'error'
  const headline = isPending
    ? t('status.checking')
    : healthy
      ? t('status.ok')
      : dbDown
        ? t('status.dbDown')
        : t('status.unreachable')

  return (
    <section
      aria-live="polite"
      className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex items-center justify-between gap-4">
        <h2 className="text-sm font-medium text-slate-500 dark:text-slate-400">
          {t('status.title')}
        </h2>
        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className="text-sm text-blue-700 hover:underline disabled:opacity-50 dark:text-blue-400"
        >
          {t('status.recheck')}
        </button>
      </div>

      <p className="mt-2 flex items-center gap-2 text-lg font-semibold">
        <span className={`h-2.5 w-2.5 rounded-full ${DOT[tone]}`} aria-hidden="true" />
        {headline}
      </p>

      {tone === 'error' && (
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          {t('status.unreachableHint')}
        </p>
      )}

      {healthy && (
        <dl className="mt-4 grid grid-cols-1 gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
          <Row label={t('status.database')}>{t('status.connected')}</Row>
          <Row label={t('status.timescaledb')}>
            {data.extensions.timescaledb ?? t('status.missing')}
          </Row>
          <Row label={t('status.vector')}>{data.extensions.vector ?? t('status.missing')}</Row>
          <Row label={t('status.twins')}>{data.twin_models.join(', ')}</Row>
          <Row label={t('status.version')}>{data.version}</Row>
        </dl>
      )}
    </section>
  )
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-slate-100 py-1 dark:border-slate-800">
      <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
      <dd className="font-mono">{children}</dd>
    </div>
  )
}
