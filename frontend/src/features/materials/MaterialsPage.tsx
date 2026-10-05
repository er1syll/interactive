import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client.ts'
import type { Course, MaterialDocument } from '../../api/types.ts'
import { PageHeader } from '../../components/PageHeader.tsx'
import { Badge, type Tone } from '../../components/ui/Badge.tsx'
import { Button, buttonClass } from '../../components/ui/Button.tsx'
import { Card, Loading, Notice, Spinner } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { formatDateTime } from '../../lib/format.ts'
import { viewerLink } from './viewerLink.ts'

const ACCEPT = '.pdf,.docx,.md,.markdown,.txt'
const STATUS_TONE: Record<MaterialDocument['status'], Tone> = {
  uploaded: 'neutral',
  processing: 'blue',
  ready: 'green',
  failed: 'red',
}
const KIND: Record<string, string> = {
  'application/pdf': 'PDF',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'DOCX',
  'text/markdown': 'Markdown',
  'text/plain': 'TXT',
}

export const documentsKey = (courseId: string) => ['courses', courseId, 'documents'] as const

function formatSize(bytes: number, lng: string): string {
  const mb = bytes / (1024 * 1024)
  return mb >= 1
    ? `${new Intl.NumberFormat(lng, { maximumFractionDigits: 1 }).format(mb)} MB`
    : `${Math.max(1, Math.round(bytes / 1024))} KB`
}

/** Course materials the AI tutor searches and cites: upload, status, manage. */
export function MaterialsPage() {
  const { t } = useTranslation()
  const courses = useQuery({
    queryKey: ['courses'],
    queryFn: ({ signal }) => api<Course[]>('/api/courses', { signal }),
  })
  const teaching = (courses.data ?? []).filter((c) => c.role === 'teacher')
  const [chosen, setChosen] = useState<string | null>(null)
  const course = teaching.find((c) => c.id === chosen) ?? teaching[0]

  return (
    <>
      <PageHeader title={t('materials.title')} subtitle={t('materials.subtitle')} />
      {courses.isPending && <Loading />}
      {courses.error && <Notice tone="error">{errorMessage(courses.error, t)}</Notice>}
      {courses.data && teaching.length === 0 && <Notice>{t('materials.noCourses')}</Notice>}
      {course && (
        <div className="space-y-6">
          {teaching.length > 1 && (
            <label className="block max-w-md text-sm font-medium">
              {t('materials.course')}
              <select
                className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
                value={course.id}
                onChange={(e) => setChosen(e.target.value)}
              >
                {teaching.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} · {c.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          <UploadForm course={course} />
          <DocumentTable course={course} />
        </div>
      )}
    </>
  )
}

function UploadForm({ course }: { course: Course }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const input = useRef<HTMLInputElement | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const upload = useMutation({
    mutationFn: () => {
      const form = new FormData()
      form.append('file', file!)
      if (title.trim()) form.append('title', title.trim())
      return api<MaterialDocument>(`/api/courses/${course.id}/documents`, { method: 'POST', body: form })
    },
    onSuccess: () => {
      setFile(null)
      setTitle('')
      if (input.current) input.current.value = ''
      void queryClient.invalidateQueries({ queryKey: documentsKey(course.id) })
      void queryClient.invalidateQueries({ queryKey: ['courses'] })
    },
  })

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (file) upload.mutate()
  }

  return (
    <Card>
      <h2 className="mb-1 font-semibold">{t('materials.upload')}</h2>
      <p className="mb-4 text-sm text-slate-600 dark:text-slate-400">{t('materials.uploadHint')}</p>
      <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium">
          {t('materials.file')}
          <input
            ref={input}
            type="file"
            accept={ACCEPT}
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="mt-1 block text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:font-medium dark:file:bg-slate-800"
          />
        </label>
        <label className="min-w-56 flex-1 text-sm font-medium">
          {t('materials.titleLabel')}
          <input
            value={title}
            maxLength={200}
            placeholder={t('materials.titlePlaceholder')}
            onChange={(e) => setTitle(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          />
        </label>
        <Button type="submit" disabled={!file || upload.isPending}>
          {upload.isPending && <Spinner className="h-4 w-4 text-current" />}
          {t('materials.uploadButton')}
        </Button>
      </form>
      {upload.error && (
        <div className="mt-3">
          <Notice tone="error">{errorMessage(upload.error, t)}</Notice>
        </div>
      )}
    </Card>
  )
}

function DocumentTable({ course }: { course: Course }) {
  const { t, i18n } = useTranslation()
  const lng = i18n.language
  const queryClient = useQueryClient()
  const documents = useQuery({
    queryKey: documentsKey(course.id),
    queryFn: ({ signal }) => api<MaterialDocument[]>(`/api/courses/${course.id}/documents`, { signal }),
    // Processing happens in the background: check again until it's done.
    refetchInterval: (query) =>
      query.state.data?.some((d) => d.status === 'uploaded' || d.status === 'processing') ? 1500 : false,
  })
  const [confirming, setConfirming] = useState<string | null>(null)
  const [actionError, setActionError] = useState<unknown>(null)

  async function act(action: () => Promise<unknown>) {
    setActionError(null)
    try {
      await action()
    } catch (err) {
      setActionError(err)
    } finally {
      setConfirming(null)
      void queryClient.invalidateQueries({ queryKey: documentsKey(course.id) })
      void queryClient.invalidateQueries({ queryKey: ['courses'] })
    }
  }

  if (documents.isPending) return <Loading />
  if (documents.error) return <Notice tone="error">{errorMessage(documents.error, t)}</Notice>
  if (documents.data.length === 0) return <Notice>{t('materials.empty')}</Notice>

  return (
    <div className="space-y-3">
      {actionError !== null && <Notice tone="error">{errorMessage(actionError, t)}</Notice>}
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs tracking-wide text-slate-500 uppercase dark:border-slate-800 dark:text-slate-400">
            <tr>
              <th className="px-4 py-3 font-medium">{t('materials.name')}</th>
              <th className="px-4 py-3 font-medium">{t('materials.size')}</th>
              <th className="px-4 py-3 font-medium">{t('materials.status')}</th>
              <th className="px-4 py-3 font-medium">{t('materials.added')}</th>
              <th className="px-4 py-3">
                <span className="sr-only">{t('materials.actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {documents.data.map((d) => (
              <tr key={d.id}>
                <td className="px-4 py-3">
                  <div className="font-medium">{d.title}</div>
                  <div className="text-xs text-slate-500 dark:text-slate-400">
                    {KIND[d.mime] ?? d.mime} · {d.filename}
                  </div>
                </td>
                <td className="px-4 py-3 tabular-nums whitespace-nowrap">
                  {formatSize(d.size_bytes, lng)}
                  {d.status === 'ready' && (
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {d.pages != null && `${t('materials.pages', { count: d.pages })} · `}
                      {t('materials.chunks', { count: d.chunks ?? 0 })}
                    </div>
                  )}
                </td>
                <td className="px-4 py-3">
                  <span className="flex items-center gap-2">
                    {(d.status === 'uploaded' || d.status === 'processing') && <Spinner className="h-4 w-4" />}
                    <Badge tone={STATUS_TONE[d.status]}>{t(`materials.status_${d.status}`)}</Badge>
                  </span>
                  {d.status === 'failed' && d.error && (
                    <p className="mt-1 max-w-xs text-xs text-red-700 dark:text-red-400">{d.error}</p>
                  )}
                  {d.needs_reindex && (
                    <p className="mt-1 text-xs text-amber-700 dark:text-amber-400">{t('materials.needsReindex')}</p>
                  )}
                </td>
                <td className="px-4 py-3 whitespace-nowrap">{formatDateTime(d.created_at, lng)}</td>
                <td className="px-4 py-3">
                  <div className="flex justify-end gap-1">
                    <a
                      href={viewerLink(d.id, d.title)}
                      target="_blank"
                      rel="noopener"
                      className={buttonClass('ghost', 'px-2 py-1')}
                    >
                      {t('materials.open')}
                    </a>
                    {(d.status === 'failed' || d.needs_reindex) && (
                      <Button
                        variant="ghost"
                        className="px-2 py-1"
                        onClick={() => void act(() => api(`/api/documents/${d.id}/reprocess`, { method: 'POST' }))}
                      >
                        {t('materials.reprocess')}
                      </Button>
                    )}
                    {confirming === d.id ? (
                      <Button
                        className="bg-red-700 px-2 py-1 hover:bg-red-800"
                        onClick={() => void act(() => api(`/api/documents/${d.id}`, { method: 'DELETE' }))}
                      >
                        {t('materials.confirmDelete')}
                      </Button>
                    ) : (
                      <Button variant="ghost" className="px-2 py-1" onClick={() => setConfirming(d.id)}>
                        {t('materials.delete')}
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
