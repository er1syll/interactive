import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useAssignment, useSubmissions } from '../../api/queries.ts'
import type { Progress, StudentRow } from '../../api/types.ts'
import { PageHeader } from '../../components/PageHeader.tsx'
import { ProgressBadge } from '../../components/ProgressBadge.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Loading, Notice } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { formatDateTime, formatNumber, formatRelative } from '../../lib/format.ts'

const ORDER: Progress[] = ['not_started', 'in_progress', 'submitted', 'graded', 'abandoned']

function score(row: StudentRow): number | null {
  return row.submission ? (row.submission.final_score ?? row.submission.auto_score ?? null) : null
}

export function SubmissionsPage() {
  const { t, i18n } = useTranslation()
  const lng = i18n.language
  const { assignmentId = '' } = useParams()
  const assignment = useAssignment(assignmentId)
  const submissions = useSubmissions(assignmentId)

  if (assignment.isPending || submissions.isPending) return <Loading />
  const error = assignment.error ?? submissions.error
  if (error || !assignment.data || !submissions.data) {
    return <Notice tone="error">{errorMessage(error, t)}</Notice>
  }

  const a = assignment.data
  const { rows, max_score } = submissions.data
  const counts = ORDER.map((p) => [p, rows.filter((r) => r.progress === p).length] as const).filter(
    ([, n]) => n > 0,
  )

  return (
    <>
      <PageHeader
        back={{ to: '/t/assignments', label: t('teacher.assignmentsTitle') }}
        title={a.lab.title}
        subtitle={`${a.group.name} · ${t('assignment.due')}: ${formatDateTime(a.due_at, lng)}`}
      />

      <div className="mb-4 flex flex-wrap gap-2" aria-label={t('teacher.summary')}>
        {counts.map(([progress, n]) => (
          <span key={progress} className="flex items-center gap-1.5 text-sm">
            <ProgressBadge progress={progress} />
            <span className="font-medium tabular-nums">{n}</span>
          </span>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500 dark:border-slate-800 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3 font-medium">{t('teacher.student')}</th>
              <th className="px-4 py-3 font-medium">{t('teacher.progress')}</th>
              <th className="px-4 py-3 font-medium">{t('assignment.attempts')}</th>
              <th className="px-4 py-3 font-medium">{t('teacher.lastStarted')}</th>
              <th className="px-4 py-3 font-medium">{t('teacher.submitted')}</th>
              <th className="px-4 py-3 text-right font-medium">{t('teacher.score')}</th>
              <th className="px-4 py-3">
                <span className="sr-only">{t('teacher.open')}</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {rows.map((row) => {
              const points = score(row)
              return (
                <tr key={row.student.id}>
                  <td className="px-4 py-3">
                    <div className="font-medium">{row.student.full_name}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">{row.student.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    <ProgressBadge progress={row.progress} />
                  </td>
                  <td className="px-4 py-3 tabular-nums">
                    {row.attempts_used} / {a.max_attempts}
                  </td>
                  <td className="px-4 py-3">
                    {row.last_started_at ? formatRelative(row.last_started_at, lng) : '—'}
                  </td>
                  <td className="px-4 py-3">
                    {row.submission ? (
                      <span className="flex items-center gap-2">
                        {formatDateTime(row.submission.submitted_at, lng)}
                        {row.submission.is_late && <Badge tone="amber">{t('teacher.late')}</Badge>}
                      </span>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {points === null ? '—' : `${formatNumber(points, lng)} / ${formatNumber(max_score, lng)}`}
                  </td>
                  <td className="px-4 py-3 text-right">
                    {row.submission && (
                      <Link
                        to={`/submissions/${row.submission.id}`}
                        className="font-medium text-blue-700 hover:underline dark:text-blue-400"
                        aria-label={`${t('teacher.open')}: ${row.student.full_name}`}
                      >
                        {t('teacher.open')} →
                      </Link>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}
