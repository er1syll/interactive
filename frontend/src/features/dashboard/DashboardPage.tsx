import { useTranslation } from 'react-i18next'

import { useAssignments } from '../../api/queries.ts'
import { PageHeader } from '../../components/PageHeader.tsx'
import { Card, Loading, Notice } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { useAuthStore } from '../../stores/authStore.ts'
import { AssignmentCard } from './AssignmentCard.tsx'

export function DashboardPage() {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const { data, isPending, error } = useAssignments()
  const groups = user?.groups.map((g) => g.name).join(', ')

  return (
    <>
      <PageHeader
        title={t('dashboard.title')}
        subtitle={
          user && (groups ? t('dashboard.helloGroup', { name: user.full_name, groups }) : user.full_name)
        }
      />
      {isPending ? (
        <Loading />
      ) : error ? (
        <Notice tone="error">{errorMessage(error, t)}</Notice>
      ) : data.length === 0 ? (
        <Card className="text-center text-slate-600 dark:text-slate-400">{t('dashboard.empty')}</Card>
      ) : (
        <div className="grid gap-5 md:grid-cols-2">
          {data.map((assignment) => (
            <AssignmentCard key={assignment.id} assignment={assignment} />
          ))}
        </div>
      )}
    </>
  )
}
