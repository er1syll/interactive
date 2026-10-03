import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useAssignments } from '../../api/queries.ts'
import type { AssignmentSummary } from '../../api/types.ts'
import { PageHeader } from '../../components/PageHeader.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Card, Loading, Notice } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { formatDateTime, formatRelative } from '../../lib/format.ts'

function StateBadge({ assignment }: { assignment: AssignmentSummary }) {
  const { t } = useTranslation()
  if (!assignment.is_open) return <Badge tone="neutral">{t('teacher.upcoming')}</Badge>
  if (assignment.is_overdue) return <Badge tone="amber">{t('teacher.closed')}</Badge>
  return <Badge tone="green">{t('teacher.open')}</Badge>
}

export function TeacherAssignmentsPage() {
  const { t, i18n } = useTranslation()
  const { data, isPending, error } = useAssignments()

  return (
    <>
      <PageHeader title={t('teacher.assignmentsTitle')} subtitle={t('teacher.assignmentsSubtitle')} />
      {isPending ? (
        <Loading />
      ) : error ? (
        <Notice tone="error">{errorMessage(error, t)}</Notice>
      ) : data.length === 0 ? (
        <Card className="text-center text-slate-600 dark:text-slate-400">{t('teacher.empty')}</Card>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">{t('teacher.lab')}</th>
                <th className="px-4 py-3 font-medium">{t('teacher.group')}</th>
                <th className="px-4 py-3 font-medium">{t('assignment.due')}</th>
                <th className="px-4 py-3 font-medium">{t('teacher.state')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.map((a) => (
                <tr key={a.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/50">
                  <td className="px-4 py-3">
                    <Link to={`/t/assignments/${a.id}`} className="font-medium text-blue-700 hover:underline dark:text-blue-400">
                      {a.lab.title}
                    </Link>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {a.course.code} · {a.course.title}
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">{a.group.name}</td>
                  <td className="whitespace-nowrap px-4 py-3">
                    {formatDateTime(a.due_at, i18n.language)}
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {formatRelative(a.due_at, i18n.language)}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <StateBadge assignment={a} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
