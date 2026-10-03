import { useTranslation } from 'react-i18next'

import { SystemStatus } from './SystemStatus.tsx'

const FEATURES = ['twins', 'tutor', 'bench'] as const

export function HomePage() {
  const { t } = useTranslation()

  return (
    <div className="space-y-10">
      <section className="max-w-2xl">
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{t('home.title')}</h1>
        <p className="mt-3 text-lg text-slate-600 dark:text-slate-300">{t('home.subtitle')}</p>
      </section>

      <section className="grid gap-4 sm:grid-cols-3">
        {FEATURES.map((key) => (
          <div
            key={key}
            className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
          >
            <h2 className="font-semibold">{t(`home.features.${key}.title`)}</h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
              {t(`home.features.${key}.text`)}
            </p>
          </div>
        ))}
      </section>

      <SystemStatus />
    </div>
  )
}
