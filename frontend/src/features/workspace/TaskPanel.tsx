import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client.ts'
import type { SessionOut, SubmissionOut, TaskPublic } from '../../api/types.ts'
import { Markdown } from '../../components/Markdown.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { Notice, Spinner } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'

const SAVE_DELAY_MS = 800

type Draft = Record<string, number | string | null>
type SaveState = 'idle' | 'saving' | 'saved' | 'error'

/** "2,01" and "2.01" both mean 2.01; empty means no answer; anything else is invalid. */
export function parseNumber(text: string): number | null | 'invalid' {
  const trimmed = text.trim().replace(',', '.')
  if (trimmed === '') return null
  const value = Number(trimmed)
  return Number.isFinite(value) ? value : 'invalid'
}

function initialTexts(tasks: TaskPublic[], draft: Draft, lng: string): Record<string, string> {
  // Saved numbers are shown the way the student types them (2,01 in Russian).
  const format = new Intl.NumberFormat(lng, { useGrouping: false, maximumFractionDigits: 10 })
  return Object.fromEntries(
    tasks
      .filter((task) => task.type === 'numeric' || task.type === 'observation')
      .map((task) => {
        const value = draft[task.id]
        return [task.id, typeof value === 'number' ? format.format(value) : '']
      }),
  )
}

export function TaskPanel({
  session,
  canEdit,
  onSubmitted,
}: {
  session: SessionOut
  canEdit: boolean
  /** Shows the "Submit" button; called with the graded submission. */
  onSubmitted?: (submission: SubmissionOut) => void
}) {
  const { t, i18n } = useTranslation()
  const tasks = session.lab.tasks
  const [texts, setTexts] = useState(() => initialTexts(tasks, session.draft_answers, i18n.language))
  const [choices, setChoices] = useState<Record<string, number | null>>(() =>
    Object.fromEntries(
      tasks
        .filter((task) => task.type === 'choice')
        .map((task) => {
          const value = session.draft_answers[task.id]
          return [task.id, typeof value === 'number' ? value : null]
        }),
    ),
  )
  const [saveState, setSaveState] = useState<SaveState>('idle')
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const latest = useRef({ texts, choices })
  latest.current = { texts, choices }

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current)
  }, [])

  function scheduleSave() {
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => void save(), SAVE_DELAY_MS)
  }

  /** Answers as the API takes them (invalid numbers are left out). */
  function collect(): Draft {
    const answers: Draft = {}
    for (const [id, text] of Object.entries(latest.current.texts)) {
      const parsed = parseNumber(text)
      if (parsed !== 'invalid') answers[id] = parsed
    }
    return Object.assign(answers, latest.current.choices)
  }

  async function save() {
    setSaveState('saving')
    try {
      await api(`/api/sessions/${session.id}/draft`, { method: 'PUT', body: { answers: collect() } })
      setSaveState('saved')
    } catch {
      setSaveState('error')
    }
  }

  const [confirming, setConfirming] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<unknown>(null)
  const hasInvalid = Object.values(texts).some((text) => parseNumber(text) === 'invalid')
  const unanswered = tasks.filter((task) => {
    if (task.type === 'choice') return choices[task.id] == null
    if (task.id in texts) return parseNumber(texts[task.id] ?? '') === null
    return false
  }).length

  async function submit() {
    if (timer.current) clearTimeout(timer.current) // the submission carries the answers
    setSubmitting(true)
    setSubmitError(null)
    try {
      const submission = await api<SubmissionOut>(`/api/sessions/${session.id}/submission`, {
        method: 'POST',
        body: { answers: collect() },
      })
      onSubmitted?.(submission)
    } catch (err) {
      setSubmitError(err)
      setSubmitting(false)
    }
  }

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-semibold">{t('lab.tasks')}</h2>
        <span className="text-xs text-slate-500 dark:text-slate-400" aria-live="polite">
          {saveState === 'saving' && t('workspace.saving')}
          {saveState === 'saved' && t('workspace.saved')}
          {saveState === 'error' && <span className="text-red-700 dark:text-red-400">{t('workspace.saveError')}</span>}
        </span>
      </div>
      <ol className="space-y-4">
        {tasks.map((task) => (
          <li key={task.id} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
            <div className="mb-2 flex items-start gap-2">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-semibold dark:bg-slate-800">
                {task.order_index}
              </span>
              <Markdown className="text-sm">{task.prompt_md}</Markdown>
            </div>
            {(task.type === 'numeric' || task.type === 'observation') && (
              <NumericAnswer
                id={task.id}
                text={texts[task.id] ?? ''}
                disabled={!canEdit}
                onChange={(text) => {
                  setTexts({ ...texts, [task.id]: text })
                  scheduleSave()
                }}
              />
            )}
            {task.type === 'choice' && (
              <fieldset className="space-y-1" disabled={!canEdit}>
                {(task.choices ?? []).map((choice, index) => (
                  <label key={choice} className="flex items-center gap-2 text-sm">
                    <input
                      type="radio"
                      name={`task-${task.id}`}
                      checked={choices[task.id] === index}
                      onChange={() => {
                        setChoices({ ...choices, [task.id]: index })
                        scheduleSave()
                      }}
                    />
                    {choice}
                  </label>
                ))}
              </fieldset>
            )}
            <div className="mt-2">
              <Badge tone="blue">{t('lab.points', { count: task.points })}</Badge>
            </div>
          </li>
        ))}
      </ol>

      {canEdit && onSubmitted && (
        <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
          {!confirming ? (
            <Button className="w-full" onClick={() => setConfirming(true)}>
              {t('workspace.submit')}
            </Button>
          ) : (
            <div role="group" aria-label={t('workspace.submitTitle')} className="space-y-3">
              <p className="font-semibold">{t('workspace.submitTitle')}</p>
              <p className="text-sm text-slate-600 dark:text-slate-400">{t('workspace.submitText')}</p>
              {unanswered > 0 && (
                <p className="text-sm text-amber-700 dark:text-amber-400">
                  {t('workspace.unanswered', { count: unanswered })}
                </p>
              )}
              {hasInvalid && <Notice tone="error">{t('workspace.fixInvalid')}</Notice>}
              {submitError !== null && <Notice tone="error">{errorMessage(submitError, t)}</Notice>}
              <div className="flex gap-2">
                <Button className="flex-1" onClick={() => void submit()} disabled={hasInvalid || submitting}>
                  {submitting && <Spinner className="h-4 w-4 text-current" />}
                  {t('workspace.confirmSubmit')}
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setConfirming(false)
                    setSubmitError(null)
                  }}
                  disabled={submitting}
                >
                  {t('workspace.cancel')}
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function NumericAnswer({
  id,
  text,
  disabled,
  onChange,
}: {
  id: string
  text: string
  disabled: boolean
  onChange: (text: string) => void
}) {
  const { t } = useTranslation()
  const invalid = parseNumber(text) === 'invalid'
  return (
    <div>
      <input
        id={`answer-${id}`}
        aria-label={t('workspace.answer')}
        aria-invalid={invalid}
        inputMode="decimal"
        autoComplete="off"
        placeholder={t('workspace.answerPlaceholder')}
        className={`block w-full rounded-md border bg-white px-3 py-1.5 text-sm tabular-nums disabled:opacity-60 dark:bg-slate-950 ${
          invalid ? 'border-red-500' : 'border-slate-300 dark:border-slate-700'
        }`}
        value={text}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      />
      {invalid && <p className="mt-1 text-xs text-red-700 dark:text-red-400">{t('workspace.invalidNumber')}</p>}
    </div>
  )
}
