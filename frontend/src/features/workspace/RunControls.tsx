import { useTranslation } from 'react-i18next'

import { Badge, type Tone } from '../../components/ui/Badge.tsx'
import { Button } from '../../components/ui/Button.tsx'
import type { ConnectionState } from '../../realtime/socket.ts'
import type { LiveRun } from '../../stores/liveStore.ts'

const CONNECTION_TONE: Record<ConnectionState, Tone> = {
  connecting: 'neutral',
  ready: 'green',
  reconnecting: 'amber',
  closed: 'neutral',
  failed: 'red',
}

export function RunControls({
  run,
  connection,
  canControl,
  busy,
  pendingReset,
  onStart,
  onPause,
  onResume,
  onStop,
  onReset,
}: {
  run: LiveRun | null
  connection: ConnectionState
  canControl: boolean
  busy: boolean
  pendingReset: boolean
  onStart: () => void
  onPause: () => void
  onResume: () => void
  onStop: () => void
  onReset: () => void
}) {
  const { t } = useTranslation()
  const ready = connection === 'ready' && canControl && !busy

  return (
    <div className="flex flex-wrap items-center gap-2">
      {!run && (
        <Button onClick={onStart} disabled={!ready}>
          ▶ {t('workspace.start')}
        </Button>
      )}
      {run?.status === 'running' && (
        <Button variant="secondary" onClick={onPause} disabled={!ready}>
          ❚❚ {t('workspace.pause')}
        </Button>
      )}
      {run?.status === 'paused' && (
        <Button onClick={onResume} disabled={!ready}>
          ▶ {t('workspace.resume')}
        </Button>
      )}
      {run && (
        <>
          <Button variant="secondary" onClick={onStop} disabled={!ready}>
            ■ {t('workspace.stop')}
          </Button>
          <Button
            variant={pendingReset ? 'primary' : 'ghost'}
            onClick={onReset}
            disabled={!ready}
            title={t('workspace.resetHint')}
          >
            ⟲ {t('workspace.reset')}
          </Button>
        </>
      )}
      <span className="ml-auto flex items-center gap-2">
        {run && <Badge tone={run.status === 'running' ? 'blue' : 'amber'}>{t(`workspace.run_${run.status}`)}</Badge>}
        <Badge tone={CONNECTION_TONE[connection]}>{t(`workspace.connection.${connection}`)}</Badge>
      </span>
    </div>
  )
}
