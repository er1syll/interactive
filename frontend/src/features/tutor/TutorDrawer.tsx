import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api, ApiError } from '../../api/client.ts'
import { askTutor } from '../../api/tutor.ts'
import { Sources } from './Sources.tsx'
import type { Conversation, Proposal, SessionOut, TutorMessage } from '../../api/types.ts'
import { Markdown } from '../../components/Markdown.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import { Notice, Spinner } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { formatNumber } from '../../lib/format.ts'
import type { Params } from '../../realtime/protocol.ts'
import type { LiveRun } from '../../stores/liveStore.ts'

const OPEN_KEY = 'twinlab.tutor.open'
const MAX_QUESTION = 2000

type ChatMessage = Pick<TutorMessage, 'role' | 'content' | 'proposals' | 'citations' | 'flagged' | 'rating'> & {
  id: number | string
}

export const tutorKey = (sessionId: string) => ['tutor', sessionId] as const

function readOpen(): boolean {
  try {
    return localStorage.getItem(OPEN_KEY) === '1'
  } catch {
    return false
  }
}

function saveOpen(open: boolean) {
  try {
    localStorage.setItem(OPEN_KEY, open ? '1' : '0')
  } catch {
    // Not remembered; fine.
  }
}

/** The AI tutor: a button in the workspace and a chat drawer (docs/07_frontend.md §4.2). */
export function TutorDrawer({
  session,
  run,
  params,
  canApply,
  onApply,
}: {
  session: SessionOut
  run: LiveRun | null
  /** Values the student currently has (to show "0,02 → 0,05" on proposals). */
  params: Params
  canApply: boolean
  onApply: (proposal: Proposal) => void
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(readOpen)

  function toggle(next: boolean) {
    setOpen(next)
    saveOpen(next)
  }

  return (
    <>
      {!open && (
        <button
          type="button"
          onClick={() => toggle(true)}
          className="fixed right-5 bottom-5 z-30 flex items-center gap-2 rounded-full bg-violet-700 px-5 py-3 text-sm font-semibold text-white shadow-lg hover:bg-violet-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-600 dark:bg-violet-500 dark:text-slate-950 dark:hover:bg-violet-400"
        >
          <span aria-hidden>✦</span>
          {t('tutor.open')}
        </button>
      )}
      {open && (
        <TutorPanel
          session={session}
          run={run}
          params={params}
          canApply={canApply}
          onApply={onApply}
          onClose={() => toggle(false)}
        />
      )}
    </>
  )
}

function TutorPanel({
  session,
  run,
  params,
  canApply,
  onApply,
  onClose,
}: {
  session: SessionOut
  run: LiveRun | null
  params: Params
  canApply: boolean
  onApply: (proposal: Proposal) => void
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const queryClient = useQueryClient()
  const conversation = useQuery({
    queryKey: tutorKey(session.id),
    queryFn: () =>
      api<Conversation>('/api/tutor/conversations', { method: 'POST', body: { session_id: session.id } }),
    staleTime: Infinity,
  })
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [question, setQuestion] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [handled, setHandled] = useState<Record<string, 'applied' | 'dismissed'>>({})
  const abort = useRef<AbortController | null>(null)
  const bottom = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (conversation.data) setMessages(conversation.data.messages)
  }, [conversation.data])
  useEffect(() => () => abort.current?.abort(), [])
  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: 'end' })
  }, [messages])

  async function send(text: string) {
    const content = text.trim()
    const chat = conversation.data
    if (!content || !chat || streaming) return
    setQuestion('')
    setNotice(null)
    setStreaming(true)
    const pendingId = `pending-${Date.now()}`
    setMessages((m) => [
      ...m,
      { id: `q-${pendingId}`, role: 'user', content, proposals: [], citations: [], flagged: false, rating: null },
      { id: pendingId, role: 'assistant', content: '', proposals: [], citations: [], flagged: false, rating: null },
    ])
    const update = (change: (m: ChatMessage) => ChatMessage) =>
      setMessages((all) => all.map((m) => (m.id === pendingId ? change(m) : m)))

    abort.current = new AbortController()
    try {
      await askTutor(
        chat.id,
        content,
        (event) => {
          if (event.event === 'token') update((m) => ({ ...m, content: m.content + event.data.text }))
          else if (event.event === 'tool') update((m) => ({ ...m, proposals: [...m.proposals, event.data.input] }))
          else if (event.event === 'citation') update((m) => ({ ...m, citations: [...m.citations, event.data] }))
          else if (event.event === 'error') setNotice(t(`tutor.errors.${event.data.code}`, { defaultValue: t('tutor.errors.llm_unavailable') }))
          else if (event.event === 'done')
            update((m) => ({ ...m, id: event.data.message_id, flagged: event.data.flagged }))
        },
        abort.current.signal,
      )
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      setMessages((all) => all.filter((m) => m.id !== pendingId))
      if (err instanceof ApiError && err.status === 429) {
        setNotice(t('tutor.errors.limit', { minutes: Math.max(1, Math.ceil((err.retryAfter ?? 60) / 60)) }))
      } else {
        setNotice(errorMessage(err, t))
      }
    } finally {
      setStreaming(false)
      void queryClient.invalidateQueries({ queryKey: tutorKey(session.id) })
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void send(question)
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      void send(question)
    }
  }

  async function rate(message: ChatMessage, value: -1 | 1) {
    if (typeof message.id !== 'number') return
    const rating = message.rating === value ? null : value
    setMessages((all) => all.map((m) => (m.id === message.id ? { ...m, rating } : m)))
    await api(`/api/tutor/messages/${message.id}/rating`, { method: 'PUT', body: { rating } }).catch(() => undefined)
  }

  const chat = conversation.data
  const runText = run ? t(`tutor.run_${run.status}`) : t('tutor.noRun')
  const finished = session.runs.filter((r) => r.status === 'stopped' || r.status === 'failed').length

  return (
    <aside
      role="dialog"
      aria-label={t('tutor.title')}
      className="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-slate-200 bg-white shadow-2xl sm:w-[420px] dark:border-slate-800 dark:bg-slate-900"
    >
      <header className="flex items-start justify-between gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-800">
        <div>
          <h2 className="flex items-center gap-2 font-semibold">
            <span aria-hidden className="text-violet-600 dark:text-violet-400">✦</span>
            {t('tutor.title')}
          </h2>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {chat && <Badge tone="violet">{t(`tutor.mode_${chat.tutor_mode}`)}</Badge>}
            {chat?.provider === 'fake' && (
              <span title={t('tutor.demoHint')}>
                <Badge tone="amber">{t('tutor.demo')}</Badge>
              </span>
            )}
          </div>
        </div>
        <Button variant="ghost" className="px-2 py-1" onClick={onClose} aria-label={t('tutor.close')}>
          ✕
        </Button>
      </header>

      <p className="border-b border-slate-100 bg-slate-50 px-4 py-2 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
        {t('tutor.sees')}: {runText}
        {run && ` · ${Object.entries(run.params).filter(([k]) => !session.variant.locked.includes(k)).map(([k, v]) => `${k} = ${formatNumber(v, i18n.language)}`).join(', ')}`}
        {' · '}
        {t('tutor.finishedRuns', { count: finished })}
        {chat && chat.materials > 0 && ` · ${t('tutor.materials', { count: chat.materials })}`}
      </p>

      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4" aria-live="polite">
        {conversation.isPending && <Spinner />}
        {conversation.error && <Notice tone="error">{errorMessage(conversation.error, t)}</Notice>}
        {chat?.guard_active && <Notice>{t('tutor.hintsNote')}</Notice>}
        {chat && messages.length === 0 && (
          <div className="space-y-3 text-sm text-slate-600 dark:text-slate-400">
            <p>{t('tutor.empty')}</p>
            <div className="flex flex-wrap gap-2">
              {(['suggest1', 'suggest2', 'suggest3'] as const).map((key) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => void send(t(`tutor.${key}`))}
                  className="rounded-full border border-violet-200 px-3 py-1 text-violet-800 hover:bg-violet-50 dark:border-violet-900 dark:text-violet-300 dark:hover:bg-violet-950"
                >
                  {t(`tutor.${key}`)}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((message) =>
          message.role === 'user' ? (
            <div key={message.id} className="flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-br-sm bg-blue-700 px-3 py-2 text-sm whitespace-pre-wrap text-white dark:bg-blue-600">
                {message.content}
              </p>
            </div>
          ) : (
            <div key={message.id} className="space-y-2">
              {message.content ? (
                <Markdown className="text-sm">{message.content}</Markdown>
              ) : streaming && typeof message.id === 'string' ? (
                <p className="flex items-center gap-2 text-sm text-slate-500">
                  <Spinner className="h-4 w-4" /> {t('tutor.thinking')}
                </p>
              ) : (
                <p className="text-sm text-slate-500 italic">{t('tutor.noAnswer')}</p>
              )}
              {message.flagged && <p className="text-xs text-amber-700 dark:text-amber-400">{t('tutor.masked')}</p>}
              <Sources citations={message.citations} />
              {message.proposals.map((proposal, index) => {
                const key = `${message.id}:${index}`
                return (
                  <ProposalCard
                    key={key}
                    proposal={proposal}
                    params={params}
                    state={handled[key]}
                    canApply={canApply && typeof message.id === 'number'}
                    onApply={() => {
                      onApply(proposal)
                      setHandled((h) => ({ ...h, [key]: 'applied' }))
                    }}
                    onDismiss={() => setHandled((h) => ({ ...h, [key]: 'dismissed' }))}
                  />
                )
              })}
              {typeof message.id === 'number' && (
                <div className="flex gap-1">
                  {([1, -1] as const).map((value) => (
                    <button
                      key={value}
                      type="button"
                      aria-label={t(value === 1 ? 'tutor.rateUp' : 'tutor.rateDown')}
                      aria-pressed={message.rating === value}
                      onClick={() => void rate(message, value)}
                      className={`rounded px-1.5 py-0.5 text-sm ${message.rating === value ? 'bg-slate-200 dark:bg-slate-700' : 'opacity-50 hover:opacity-100'}`}
                    >
                      {value === 1 ? '👍' : '👎'}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ),
        )}
        {notice && <Notice tone="warning">{notice}</Notice>}
        <div ref={bottom} />
      </div>

      <form onSubmit={onSubmit} className="border-t border-slate-200 p-3 dark:border-slate-800">
        <div className="flex items-end gap-2">
          <textarea
            aria-label={t('tutor.placeholder')}
            placeholder={t('tutor.placeholder')}
            rows={2}
            maxLength={MAX_QUESTION}
            value={question}
            disabled={!chat}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={onKeyDown}
            className="block max-h-40 min-h-[2.5rem] flex-1 resize-y rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
          <Button type="submit" disabled={!chat || streaming || !question.trim()}>
            {streaming ? <Spinner className="h-4 w-4 text-current" /> : t('tutor.send')}
          </Button>
        </div>
      </form>
    </aside>
  )
}

function ProposalCard({
  proposal,
  params,
  state,
  canApply,
  onApply,
  onDismiss,
}: {
  proposal: Proposal
  params: Params
  state: 'applied' | 'dismissed' | undefined
  canApply: boolean
  onApply: () => void
  onDismiss: () => void
}) {
  const { t, i18n } = useTranslation()
  if (state === 'dismissed') return null
  return (
    <div className="rounded-lg border border-violet-200 bg-violet-50 p-3 text-sm dark:border-violet-900 dark:bg-violet-950">
      <p className="mb-1 text-xs font-semibold tracking-wide text-violet-800 uppercase dark:text-violet-300">
        {t('tutor.proposal')}
      </p>
      <ul className="font-medium tabular-nums">
        {Object.entries(proposal.changes).map(([name, value]) => {
          const from = params[name]
          const showFrom = state !== 'applied' && from !== undefined && from !== value
          return (
            <li key={name}>
              {name}: {showFrom && `${formatNumber(from, i18n.language)} → `}
              {formatNumber(value, i18n.language)}
            </li>
          )
        })}
      </ul>
      {proposal.reason && <p className="mt-1 text-slate-700 dark:text-slate-300">{proposal.reason}</p>}
      {proposal.needs_reset.length > 0 && (
        <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">{t('tutor.afterReset')}</p>
      )}
      <div className="mt-2 flex gap-2">
        {state === 'applied' ? (
          <Badge tone="green">✓ {t('tutor.applied')}</Badge>
        ) : (
          <>
            <Button className="px-3 py-1" onClick={onApply} disabled={!canApply}>
              {t('tutor.apply')}
            </Button>
            <Button variant="ghost" className="px-3 py-1" onClick={onDismiss}>
              {t('tutor.dismiss')}
            </Button>
          </>
        )}
      </div>
    </div>
  )
}
