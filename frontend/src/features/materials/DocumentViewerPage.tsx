import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router'

import { fetchFile } from '../../api/client.ts'
import { Markdown } from '../../components/Markdown.tsx'
import { PageHeader } from '../../components/PageHeader.tsx'
import { buttonClass } from '../../components/ui/Button.tsx'
import { Card, Loading, Notice } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'

/**
 * A course material inside the app (opened from the tutor's sources in a new tab).
 * The file needs the access token, so it is fetched here rather than linked directly.
 */
export function DocumentViewerPage() {
  const { t } = useTranslation()
  const { documentId = '' } = useParams()
  const [params] = useSearchParams()
  const page = Number(params.get('page')) || null
  const file = useQuery({
    queryKey: ['document-file', documentId],
    queryFn: ({ signal }) => fetchFile(`/api/documents/${documentId}/file`, signal),
    staleTime: Infinity,
  })
  const url = useMemo(() => (file.data ? URL.createObjectURL(file.data.blob) : null), [file.data])
  useEffect(() => () => {
    if (url) URL.revokeObjectURL(url)
  }, [url])
  const [text, setText] = useState<string | null>(null)
  const isText = file.data?.type === 'text/markdown' || file.data?.type === 'text/plain'
  useEffect(() => {
    if (file.data && isText) void file.data.blob.text().then(setText)
  }, [file.data, isText])

  const title = params.get('title') || file.data?.filename || t('materials.forStudents')

  return (
    <>
      <PageHeader title={title} subtitle={page ? t('tutor.page', { page }) : file.data?.filename ?? undefined} />
      {file.isPending && <Loading />}
      {file.error && <Notice tone="error">{errorMessage(file.error, t)}</Notice>}
      {file.data && url && file.data.type === 'application/pdf' && (
        <iframe
          title={title}
          src={page ? `${url}#page=${page}` : url}
          className="h-[80vh] w-full rounded-xl border border-slate-200 dark:border-slate-800"
        />
      )}
      {file.data && isText && text !== null && (
        <Card>
          {file.data.type === 'text/markdown' ? (
            <Markdown>{text}</Markdown>
          ) : (
            <pre className="text-sm whitespace-pre-wrap">{text}</pre>
          )}
        </Card>
      )}
      {file.data && url && file.data.type !== 'application/pdf' && !isText && (
        <Card className="space-y-3">
          <p className="text-sm text-slate-600 dark:text-slate-400">{t('materials.noPreview')}</p>
          <a href={url} download={file.data.filename ?? 'material'} className={buttonClass('primary')}>
            {t('materials.download')}
          </a>
        </Card>
      )}
    </>
  )
}
