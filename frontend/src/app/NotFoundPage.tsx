import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

export function NotFoundPage() {
  const { t } = useTranslation()

  return (
    <div className="py-20 text-center">
      <h1 className="text-2xl font-semibold">{t('notFound.title')}</h1>
      <Link to="/" className="mt-4 inline-block text-blue-700 hover:underline dark:text-blue-400">
        {t('notFound.back')}
      </Link>
    </div>
  )
}
