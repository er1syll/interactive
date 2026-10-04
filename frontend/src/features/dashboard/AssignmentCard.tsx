import { useTranslation } from 'react-i18next'

import type { AssignmentSummary } from '../../api/types.ts'
import { ProgressBadge } from '../../components/ProgressBadge.tsx'
import { Button, ButtonLink } from '../../components/ui/Button.tsx'
import { formatDateTime, formatNumber, formatRelative } from '../../lib/format.ts'

const ACTION = {
  not_started: 'dashboard.start',
  in_progress: 'dashboard.continue',
  submitted: 'dashboard.open',
  graded: 'dashboard.open',
  abandoned: 'dashboard.open',
} as const

export function AssignmentCard({ assignment }: { assignment: AssignmentSummary }) {
  const { t, i18n } = useTranslation()
  const lng = i18n.language
  const progress = assignment.my_progress ?? 'not_started'

  return (
    <article className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {assignment.course.code} · {assignment.course.title}
          </p>
          <h2 className="mt-1 font-semibold leading-snug">{assignment.lab.title}</h2>
        </div>
        <ProgressBadge progress={progress} />
      </div>

      <dl className="mt-5 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
        <div className="col-span-2">
          <dt className="text-slate-500 dark:text-slate-400">{t('assignment.due')}</dt>
          <dd className={assignment.is_overdue ? 'font-medium text-red-700 dark:text-red-400' : ''}>
            {formatDateTime(assignment.due_at, lng)} ·{' '}
            {assignment.is_overdue ? t('assignment.overdue') : formatRelative(assignment.due_at, lng)}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500 dark:text-slate-400">{t('assignment.attempts')}</dt>
          <dd>
            {t('assignment.attemptsOf', {
              used: assignment.attempts_used ?? 0,
              max: assignment.max_attempts,
            })}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500 dark:text-slate-400">
            {assignment.my_score != null ? t('assignment.myScore') : t('assignment.maxScore')}
          </dt>
          <dd className="tabular-nums">
            {assignment.my_score != null && (
              <span className="font-semibold">{formatNumber(assignment.my_score, lng)} / </span>
            )}
            {formatNumber(assignment.max_score, lng)}
          </dd>
        </div>
      </dl>

      <div className="mt-6 flex flex-1 items-end">
        {assignment.is_open ? (
          <ButtonLink
            to={`/labs/${assignment.id}`}
            variant={progress === 'not_started' || progress === 'in_progress' ? 'primary' : 'secondary'}
          >
            {t(ACTION[progress])}
          </ButtonLink>
        ) : (
          <Button disabled variant="secondary">
            {t('assignment.opensAt', { date: formatDateTime(assignment.opens_at, lng) })}
          </Button>
        )}
      </div>
    </article>
  )
}
