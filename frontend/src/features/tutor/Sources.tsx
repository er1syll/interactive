import { useTranslation } from 'react-i18next'

import type { Citation } from '../../api/types.ts'
import { viewerLink } from '../materials/viewerLink.ts'

/** The course materials an answer cites, as [n] links that open the file (PDFs at the page). */
export function Sources({ citations }: { citations: Citation[] }) {
  const { t } = useTranslation()
  if (citations.length === 0) return null
  return (
    <div className="rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800">
      <p className="mb-1 font-semibold text-slate-600 dark:text-slate-400">{t('tutor.sources')}</p>
      <ol className="space-y-0.5">
        {citations.map((c) => (
          <li key={c.n}>
            <a
              href={viewerLink(c.document_id, c.title, c.page)}
              target="_blank"
              rel="noopener"
              className="text-blue-700 hover:underline dark:text-blue-400"
            >
              [{c.n}] {c.title}
              {c.page != null && `, ${t('tutor.page', { page: c.page })}`}
              {c.heading && ` — ${c.heading}`}
            </a>
          </li>
        ))}
      </ol>
    </div>
  )
}
