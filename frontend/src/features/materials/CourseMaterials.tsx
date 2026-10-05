import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { api } from '../../api/client.ts'
import type { MaterialDocument } from '../../api/types.ts'
import { Card } from '../../components/ui/Feedback.tsx'
import { viewerLink } from './viewerLink.ts'

/** Ready materials of a course, for students (hidden when there are none). */
export function CourseMaterials({ courseId }: { courseId: string }) {
  const { t } = useTranslation()
  const documents = useQuery({
    queryKey: ['courses', courseId, 'documents'],
    queryFn: ({ signal }) => api<MaterialDocument[]>(`/api/courses/${courseId}/documents`, { signal }),
  })
  const ready = (documents.data ?? []).filter((d) => d.status === 'ready')
  if (ready.length === 0) return null

  return (
    <Card>
      <h2 className="mb-1 font-semibold">{t('materials.forStudents')}</h2>
      <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">{t('materials.forStudentsHint')}</p>
      <ul className="space-y-1 text-sm">
        {ready.map((d) => (
          <li key={d.id}>
            <a
              href={viewerLink(d.id, d.title)}
              target="_blank"
              rel="noopener"
              className="text-blue-700 hover:underline dark:text-blue-400"
            >
              {d.title}
            </a>
          </li>
        ))}
      </ul>
    </Card>
  )
}
