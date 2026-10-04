import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { useSession } from '../../api/queries.ts'
import { PageHeader } from '../../components/PageHeader.tsx'
import { Badge } from '../../components/ui/Badge.tsx'
import { ButtonLink } from '../../components/ui/Button.tsx'
import { Loading, Notice } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { Workspace } from './Workspace.tsx'

/** The lab workspace: live twin, chart, controls and tasks of one attempt. */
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
        actions={
          session.submission_id && (
            <ButtonLink to={`/submissions/${session.submission_id}`} variant="secondary">
              {t('workspace.viewResults')}
            </ButtonLink>
          )
        }
      />
      <Workspace key={session.id} session={session} />
    </>
  )
}
