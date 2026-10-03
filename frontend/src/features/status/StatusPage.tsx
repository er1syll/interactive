import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { LanguageSwitch } from '../../components/LanguageSwitch.tsx'
import { SystemStatus } from './SystemStatus.tsx'

/** Public page: is the API up, is the database reachable (handy when setting up). */
export function StatusPage() {
  const { t } = useTranslation()
  return (
    <div className="mx-auto max-w-3xl px-4 py-10">
      <div className="mb-8 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-2 font-semibold">
          <img src="/favicon.svg" alt="" className="h-7 w-7" />
          {t('app.name')}
        </Link>
        <LanguageSwitch />
      </div>
      <SystemStatus />
    </div>
  )
}
