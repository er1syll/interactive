import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { useAssignment, useSession, useStartSession } from '../../api/queries.ts'
import type { AssignmentDetail } from '../../api/types.ts'
import { Markdown } from '../../components/Markdown.tsx'
import { PageHeader } from '../../components/PageHeader.tsx'
import { ParamTable } from '../../components/ParamTable.tsx'
import { ProgressBadge } from '../../components/ProgressBadge.tsx'
import { TaskList } from '../../components/TaskList.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { Card, Loading, Notice, Spinner } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { formatDateTime, formatNumber, formatRelative } from '../../lib/format.ts'
import { CourseMaterials } from '../materials/CourseMaterials.tsx'

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-3 text-lg font-semibold">{title}</h2>
      {children}
    </section>
  )
}

function startLabel(a: AssignmentDetail, hasActive: boolean): string {
  if (hasActive) return 'lab.continue'
  return (a.attempts_used ?? 0) > 0 ? 'lab.newAttempt' : 'lab.start'
}

export function LabIntroPage() {
  const { t, i18n } = useTranslation()
  const lng = i18n.language
  const { assignmentId = '' } = useParams()
  const navigate = useNavigate()
  const { data: assignment, isPending, error } = useAssignment(assignmentId)
  const sessions = assignment?.my_sessions ?? []
  const latest = sessions.at(-1)
  const { data: session } = useSession(latest?.id)
  const start = useStartSession(assignmentId)

  if (isPending) return <Loading />
  if (error) return <Notice tone="error">{errorMessage(error, t)}</Notice>

  const hasActive = latest?.status === 'active'
  const noAttemptsLeft = !hasActive && (assignment.attempts_used ?? 0) >= assignment.max_attempts
  const canStart = assignment.is_open && !noAttemptsLeft

  function begin() {
    start.mutate(undefined, { onSuccess: (s) => navigate(`/workspace/${s.id}`) })
  }

  return (
    <>
      <PageHeader
        back={{ to: '/dashboard', label: t('nav.myLabs') }}
        title={assignment.lab.title}
        subtitle={`${assignment.course.code} · ${assignment.course.title}`}
      />
      <div className="grid gap-8 lg:grid-cols-3">
        <div className="space-y-8 lg:col-span-2">
          <Section title={t('lab.objectives')}>
            <Markdown>{assignment.lab.objectives_md}</Markdown>
          </Section>
          <Section title={t('lab.instructions')}>
            <Markdown>{assignment.lab.instructions_md}</Markdown>
          </Section>
          <Section title={t('lab.tasks')}>
            <TaskList tasks={assignment.lab.tasks} />
          </Section>
        </div>

        <aside className="space-y-5 lg:sticky lg:top-6 lg:self-start">
          <Card>
            <div className="flex items-center justify-between">
              <ProgressBadge progress={assignment.my_progress ?? 'not_started'} />
              <span className="text-sm text-slate-500 dark:text-slate-400">
                {t('assignment.attemptsOf', {
                  used: assignment.attempts_used ?? 0,
                  max: assignment.max_attempts,
                })}
              </span>
            </div>
            <dl className="mt-4 space-y-2 text-sm">
              <div>
                <dt className="text-slate-500 dark:text-slate-400">{t('assignment.due')}</dt>
                <dd className={assignment.is_overdue ? 'text-red-700 dark:text-red-400' : ''}>
                  {formatDateTime(assignment.due_at, lng)} ·{' '}
                  {assignment.is_overdue
                    ? t('assignment.overdue')
                    : formatRelative(assignment.due_at, lng)}
                </dd>
              </div>
              {assignment.lab.time_limit_min && (
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">{t('lab.timeLimit')}</dt>
                  <dd>{t('lab.minutes', { count: assignment.lab.time_limit_min })}</dd>
                </div>
              )}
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
            <Button className="mt-5 w-full" onClick={begin} disabled={!canStart || start.isPending}>
              {start.isPending && <Spinner className="h-4 w-4 text-current" />}
              {t(startLabel(assignment, hasActive))}
            </Button>
            {!assignment.is_open && (
              <p className="mt-2 text-sm text-slate-500">
                {t('assignment.opensAt', { date: formatDateTime(assignment.opens_at, lng) })}
              </p>
            )}
            {noAttemptsLeft && <p className="mt-2 text-sm text-slate-500">{t('errors.noAttempts')}</p>}
            {assignment.is_overdue && canStart && (
              <p className="mt-2 text-sm text-amber-700 dark:text-amber-400">{t('lab.lateNote')}</p>
            )}
            {start.error && (
              <div className="mt-3">
                <Notice tone="error">{errorMessage(start.error, t)}</Notice>
              </div>
            )}
          </Card>

          {sessions.length > 0 && (
            <Card>
              <h2 className="mb-2 font-semibold">{t('lab.attemptsTitle')}</h2>
              <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
                {sessions.map((s) => (
                  <li key={s.id} className="flex items-center justify-between gap-3 py-2">
                    <span className="flex items-center gap-2">
                      {t('workspace.attempt', { number: s.attempt_no })}
                      <Badge tone={s.status === 'active' ? 'blue' : 'neutral'}>
                        {t(`sessionStatus.${s.status}`)}
                      </Badge>
                    </span>
                    <span className="flex items-center gap-3">
                      {s.score != null && (
                        <span className="font-medium tabular-nums">
                          {formatNumber(s.score, lng)} / {formatNumber(assignment.max_score, lng)}
                        </span>
                      )}
                      <Link
                        to={s.submission_id ? `/submissions/${s.submission_id}` : `/workspace/${s.id}`}
                        className="font-medium text-blue-700 hover:underline dark:text-blue-400"
                      >
                        {s.submission_id ? t('lab.viewResults') : t('lab.open')}
                      </Link>
                    </span>
                  </li>
                ))}
              </ul>
            </Card>
          )}

          <CourseMaterials courseId={assignment.course.id} />

          <Card>
            <h2 className="mb-2 font-semibold">{t('lab.yourVariant')}</h2>
            {session ? (
              <ParamTable
                twin={session.twin}
                params={session.variant.params}
                locked={session.variant.locked}
              />
            ) : (
              <p className="text-sm text-slate-600 dark:text-slate-400">{t('lab.variantAfterStart')}</p>
            )}
          </Card>
        </aside>
      </div>
    </>
  )
}
