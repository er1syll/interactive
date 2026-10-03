import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { useSession } from '../../api/queries.ts'
import { PageHeader } from '../../components/PageHeader.tsx'
import { ParamTable } from '../../components/ParamTable.tsx'
import { TaskList } from '../../components/TaskList.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { Card, Loading, Notice } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'

/**
 * The lab workspace. MVP Step 6 shows the session (variant, tasks); Step 7 adds the
 * 3D twin, the live chart and the controls on top of the WebSocket stream.
 */
export function WorkspacePage() {
  const { t } = useTranslation()
  const { sessionId = '' } = useParams()
  const { data: session, isPending, error } = useSession(sessionId)

  if (isPending) return <Loading />
  if (error) return <Notice tone="error">{errorMessage(error, t)}</Notice>

  return (
    <>
      <PageHeader
        back={{ to: `/labs/${session.assignment_id}`, label: t('workspace.backToLab') }}
        title={session.lab.title}
        subtitle={
          <span className="flex items-center gap-2">
            {t('workspace.attempt', { number: session.attempt_no })}
            <Badge tone={session.status === 'active' ? 'blue' : 'neutral'}>
              {t(`sessionStatus.${session.status}`)}
            </Badge>
          </span>
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <div className="flex aspect-video items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-100/50 p-6 text-center dark:border-slate-700 dark:bg-slate-900/50">
            <div>
              <p className="font-medium">{t('workspace.comingSoonTitle')}</p>
              <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                {t('workspace.comingSoonText')}
              </p>
            </div>
          </div>
          <Card>
            <h2 className="mb-3 font-semibold">{t('lab.tasks')}</h2>
            <TaskList tasks={session.lab.tasks} />
          </Card>
        </div>
        <aside>
          <Card>
            <h2 className="mb-2 font-semibold">{t('lab.yourVariant')}</h2>
            <ParamTable twin={session.twin} params={session.variant.params} locked={session.variant.locked} />
          </Card>
        </aside>
      </div>
    </>
  )
}
