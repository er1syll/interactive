import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router'

import { useStartSession, useSubmission } from '../../api/queries.ts'
import type { AnswerOut, SubmissionOut } from '../../api/types.ts'
import { Markdown } from '../../components/Markdown.tsx'
import { PageHeader } from '../../components/PageHeader.tsx'
import { ParamTable } from '../../components/ParamTable.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button, ButtonLink } from '../../components/ui/Button.tsx'
import { Card, Loading, Notice, Spinner } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { formatDateTime, formatNumber } from '../../lib/format.ts'
import { useAuthStore } from '../../stores/authStore.ts'
import { TutorTranscript } from '../tutor/TutorTranscript.tsx'

function score(s: SubmissionOut): number | null {
  return s.final_score ?? s.auto_score ?? null
}

function Verdict({ answer }: { answer: AnswerOut }) {
  const { t } = useTranslation()
  if (answer.is_correct === true) return <Badge tone="green">✓ {t('results.correct')}</Badge>
  if (answer.is_correct === false) return <Badge tone="red">✗ {t('results.incorrect')}</Badge>
  if (answer.feedback === 'grading_error') return <Badge tone="amber">{t('results.gradingError')}</Badge>
  return <Badge tone="violet">{t('results.pending')}</Badge>
}

/** The answer (or the expected value) of a task as text, in the reader's language. */
function useAnswerText() {
  const { t, i18n } = useTranslation()
  const lng = i18n.language
  return {
    answer(a: AnswerOut): string {
      if (a.answer === null) return t('results.noAnswer')
      if (a.task.type === 'choice' && typeof a.answer === 'number') {
        return a.task.choices?.[a.answer] ?? String(a.answer)
      }
      return typeof a.answer === 'number' ? formatNumber(a.answer, lng, 4) : a.answer
    },
    expected(a: AnswerOut): string | null {
      const e = a.expected
      if (!e) return null
      if (e.choice != null) return a.task.choices?.[e.choice] ?? String(e.choice)
      if (e.value == null) return null
      const value = formatNumber(e.value, lng, 4)
      return e.tolerance_pct != null
        ? `${value} (${t('results.tolerance', { pct: formatNumber(e.tolerance_pct, lng) })})`
        : value
    },
  }
}

export function ResultsPage() {
  const { t, i18n } = useTranslation()
  const lng = i18n.language
  const { submissionId = '' } = useParams()
  const navigate = useNavigate()
  const user = useAuthStore((s) => s.user)
  const { data: submission, isPending, error } = useSubmission(submissionId)
  const start = useStartSession(submission?.assignment_id ?? '')
  const text = useAnswerText()

  if (isPending) return <Loading />
  if (error) return <Notice tone="error">{errorMessage(error, t)}</Notice>

  const isStudent = user?.id === submission.student.id
  const points = score(submission)
  const attemptsLeft = submission.max_attempts - submission.attempts_used
  const allCorrect = submission.answers.every((a) => a.is_correct === true)

  return (
    <>
      <PageHeader
        back={
          isStudent
            ? { to: `/labs/${submission.assignment_id}`, label: t('results.backToLab') }
            : { to: `/t/assignments/${submission.assignment_id}`, label: t('results.backToGroup') }
        }
        title={submission.lab_title}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            {!isStudent && <span className="font-medium">{submission.student.full_name} ·</span>}
            {t('workspace.attempt', { number: submission.attempt_no })} · {t('results.submittedAt')}{' '}
            {formatDateTime(submission.submitted_at, lng)}
            {submission.is_late && <Badge tone="amber">{t('results.late')}</Badge>}
          </span>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Card className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-sm text-slate-500 dark:text-slate-400">{t('results.score')}</p>
              <p className="text-3xl font-bold tabular-nums" data-testid="score">
                {points === null ? '—' : formatNumber(points, lng)}
                <span className="text-xl font-medium text-slate-400"> / {formatNumber(submission.max_score, lng)}</span>
              </p>
            </div>
            {allCorrect && <Badge tone="green">{t('results.allCorrect')}</Badge>}
          </Card>

          {!submission.expected_visible && (
            <Notice>{t('results.expectedHidden', { date: formatDateTime(submission.due_at, lng) })}</Notice>
          )}

          <ol className="space-y-3">
            {submission.answers.map((a) => {
              const expected = text.expected(a)
              return (
                <li
                  key={a.task.id}
                  className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
                >
                  <div className="flex items-start gap-3">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold dark:bg-slate-800">
                      {a.task.order_index}
                    </span>
                    <div className="min-w-0 flex-1">
                      <Markdown className="text-sm">{a.task.prompt_md}</Markdown>
                      <dl className="mt-3 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
                        <div>
                          <dt className="text-slate-500 dark:text-slate-400">
                            {isStudent ? t('results.yourAnswer') : t('results.studentAnswer')}
                          </dt>
                          <dd className={`font-medium tabular-nums ${a.answer === null ? 'text-slate-400' : ''}`}>
                            {text.answer(a)}
                          </dd>
                        </div>
                        {expected !== null && (
                          <div>
                            <dt className="text-slate-500 dark:text-slate-400">{t('results.expected')}</dt>
                            <dd className="font-medium tabular-nums">{expected}</dd>
                          </div>
                        )}
                      </dl>
                    </div>
                    <div className="flex shrink-0 flex-col items-end gap-1">
                      <Verdict answer={a} />
                      <span className="text-sm tabular-nums text-slate-600 dark:text-slate-400">
                        {formatNumber(a.score, lng)} / {formatNumber(a.task.points, lng)}
                      </span>
                    </div>
                  </div>
                </li>
              )
            })}
          </ol>
        </div>

        <aside className="space-y-4 lg:sticky lg:top-6 lg:self-start">
          <Card>
            <h2 className="mb-2 font-semibold">{isStudent ? t('results.variant') : t('results.studentVariant')}</h2>
            <ParamTable twin={submission.twin} params={submission.variant_params} />
          </Card>
          {isStudent && (
            <Card className="space-y-3">
              <p className="text-sm text-slate-600 dark:text-slate-400">
                {t('results.attemptsLeft', { count: Math.max(attemptsLeft, 0) })}
              </p>
              {attemptsLeft > 0 && (
                <Button
                  className="w-full"
                  disabled={start.isPending}
                  onClick={() => start.mutate(undefined, { onSuccess: (s) => navigate(`/workspace/${s.id}`) })}
                >
                  {start.isPending && <Spinner className="h-4 w-4 text-current" />}
                  {t('results.newAttempt')}
                </Button>
              )}
              <ButtonLink to={`/workspace/${submission.session_id}`} variant="secondary" className="w-full">
                {t('results.openWorkspace')}
              </ButtonLink>
              {start.error && <Notice tone="error">{errorMessage(start.error, t)}</Notice>}
            </Card>
          )}
          {!isStudent && <TutorTranscript conversationId={submission.tutor_conversation_id} />}
        </aside>
      </div>
    </>
  )
}
