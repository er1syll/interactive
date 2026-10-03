import { useTranslation } from 'react-i18next'

import { LANGUAGES } from '../i18n/index.ts'

export function LanguageSwitch() {
  const { t, i18n } = useTranslation()

  return (
    <div
      role="group"
      aria-label={t('lang.label')}
      className="flex rounded-lg border border-slate-200 p-0.5 text-xs font-medium dark:border-slate-700"
    >
      {LANGUAGES.map((lng) => {
        const active = i18n.resolvedLanguage === lng
        return (
          <button
            key={lng}
            type="button"
            aria-pressed={active}
            onClick={() => void i18n.changeLanguage(lng)}
            className={
              active
                ? 'rounded-md bg-slate-900 px-2.5 py-1 text-white dark:bg-slate-100 dark:text-slate-900'
                : 'rounded-md px-2.5 py-1 text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
            }
          >
            {lng.toUpperCase()}
          </button>
        )
      })}
    </div>
  )
}
