import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client.ts'
import type { Conversation } from '../../api/types.ts'
import { Markdown } from '../../components/Markdown.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Card, Notice, Spinner } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { formatNumber } from '../../lib/format.ts'
import { Sources } from './Sources.tsx'

/** Read-only tutor chat of an attempt, for the teacher's review. */
export function TutorTranscript({ conversationId }: { conversationId: string | null }) {
  const { t, i18n } = useTranslation()
  const conversation = useQuery({
    queryKey: ['tutor-transcript', conversationId],
    queryFn: ({ signal }) => api<Conversation>(`/api/tutor/conversations/${conversationId}`, { signal }),
    enabled: Boolean(conversationId),
  })
  const messages = conversation.data?.messages ?? []

  return (
    <Card>
      <h2 className="mb-3 flex items-center gap-2 font-semibold">
        <span aria-hidden className="text-violet-600 dark:text-violet-400">✦</span>
        {t('tutor.transcript')}
      </h2>
      {!conversationId || (conversation.data && messages.length === 0) ? (
        <p className="text-sm text-slate-500">{t('tutor.transcriptEmpty')}</p>
      ) : conversation.isPending ? (
        <Spinner />
      ) : conversation.error ? (
        <Notice tone="error">{errorMessage(conversation.error, t)}</Notice>
      ) : (
        <ol className="space-y-3 text-sm">
          {messages.map((m) => (
            <li key={m.id} className={m.role === 'user' ? 'rounded-lg bg-slate-50 p-2 dark:bg-slate-950' : 'px-2'}>
              <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                <span className="font-semibold">{m.role === 'user' ? t('tutor.student') : t('tutor.title')}</span>
                {m.flagged && <Badge tone="amber">{t('tutor.flagged')}</Badge>}
                {m.rating === 1 && <span aria-label={t('tutor.rateUp')}>👍</span>}
                {m.rating === -1 && <span aria-label={t('tutor.rateDown')}>👎</span>}
              </div>
              {m.role === 'user' ? (
                <p className="whitespace-pre-wrap">{m.content}</p>
              ) : (
                <Markdown className="text-sm">{m.content || t('tutor.noAnswer')}</Markdown>
              )}
              <div className="mt-1">
                <Sources citations={m.citations} />
              </div>
              {m.proposals.map((p, i) => (
                <p key={i} className="mt-1 text-xs text-violet-800 dark:text-violet-300">
                  {t('tutor.proposal')}:{' '}
                  {Object.entries(p.changes)
                    .map(([k, v]) => `${k} = ${formatNumber(v, i18n.language)}`)
                    .join(', ')}
                </p>
              ))}
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}
