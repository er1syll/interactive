import { useQueryClient } from '@tanstack/react-query'
import type { TFunction } from 'i18next'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { queryKeys } from '../../api/queries.ts'
import type { Proposal, SessionOut } from '../../api/types.ts'
import { Card, Notice } from '../../components/ui/Feedback.tsx'
import { errorMessage } from '../../lib/errors.ts'
import { createKeyedThrottle } from '../../lib/throttle.ts'
import { LiveFeedContext } from '../../realtime/feed.ts'
import type { Params } from '../../realtime/protocol.ts'
import { ControlError } from '../../realtime/socket.ts'
import { useTwinSession } from '../../realtime/useTwinSession.ts'
import { useAuthStore } from '../../stores/authStore.ts'
import { useLiveStore } from '../../stores/liveStore.ts'
import { TutorDrawer } from '../tutor/TutorDrawer.tsx'
import { LiveChart } from './LiveChart.tsx'
import { MetricsPanel } from './MetricsPanel.tsx'
import { ParamControls } from './ParamControls.tsx'
import { RunControls } from './RunControls.tsx'
import { TaskPanel } from './TaskPanel.tsx'
import { TwinViewport, useTwinPlugin, ViewportPlaceholder } from './TwinViewport.tsx'

function controlErrorMessage(error: unknown, t: TFunction): string {
  if (error instanceof ControlError) {
    return t(`controlErrors.${error.code}`, { defaultValue: error.message })
  }
  return errorMessage(error, t)
}

/** Changes in ``values`` compared with ``base``, leaving out locked parameters. */
function changes(values: Params, base: Params, locked: string[]): Params {
  return Object.fromEntries(
    Object.entries(values).filter(([name, value]) => !locked.includes(name) && base[name] !== value),
  )
}

export function Workspace({ session }: { session: SessionOut }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const userId = useAuthStore((s) => s.user?.id)
  const { feed, send } = useTwinSession(session.id, () => {
    void queryClient.invalidateQueries({ queryKey: queryKeys.session(session.id) })
  })
  const connection = useLiveStore((s) => s.connection)
  const closeCode = useLiveStore((s) => s.closeCode)
  const hello = useLiveStore((s) => s.hello)
  const run = useLiveStore((s) => s.run)
  const summary = useLiveStore((s) => s.summary)
  const plugin = useTwinPlugin(session.twin.key)

  const locked = session.variant.locked
  const live = hello?.live ?? []
  const canControl = Boolean(hello?.can_control)
  const [draft, setDraft] = useState<Params>(() => ({ ...session.variant.params }))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  // A run that started elsewhere (another tab, a reload mid-run): show its values.
  const runId = run?.id
  useEffect(() => {
    if (run) setDraft({ ...run.params })
  }, [runId])

  const pendingReset =
    run !== null &&
    Object.entries(draft).some(
      ([name, value]) => !locked.includes(name) && !live.includes(name) && run.params[name] !== value,
    )

  const sendLive = useMemo(
    () =>
      createKeyedThrottle<number>((name, value) => {
        send({ type: 'control.set', params: { [name]: value } }).catch(setError)
      }, 100),
    [send],
  )
  useEffect(() => () => sendLive.cancel(), [sendLive])

  function onParamChange(name: string, value: number) {
    setDraft((current) => ({ ...current, [name]: value }))
    if (run && live.includes(name)) sendLive(name, value)
  }

  /** A tutor proposal the student accepted: live values apply now, others with Reset. */
  function applyProposal(proposal: Proposal) {
    setDraft((current) => ({ ...current, ...proposal.changes }))
    const now = Object.fromEntries(Object.entries(proposal.changes).filter(([name]) => live.includes(name)))
    if (run && Object.keys(now).length) {
      send({ type: 'control.set', params: now, via: 'tutor' }).catch(setError)
    }
  }

  async function act(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  const isOwner = session.student.id === userId
  const readOnly = !canControl && connection === 'ready'
  const running = run?.status === 'running'

  return (
    <LiveFeedContext.Provider value={feed}>
      {connection === 'failed' && (
        <div className="mb-4">
          <Notice tone="error">
            {t(`workspace.closed.${closeCode ?? 'other'}`, { defaultValue: t('workspace.closed.other') })}
          </Notice>
        </div>
      )}
      {readOnly && (
        <div className="mb-4">
          <Notice tone="info">{isOwner ? t('workspace.readOnlySubmitted') : t('workspace.observer')}</Notice>
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-4">
          {plugin ? (
            <TwinViewport plugin={plugin} params={run ? run.params : draft} running={running} />
          ) : (
            <ViewportPlaceholder unknownTwin={plugin === null} />
          )}

          <Card className="space-y-3">
            <RunControls
              run={run}
              connection={connection}
              canControl={canControl}
              busy={busy}
              pendingReset={pendingReset}
              onStart={() => void act(() => send({ type: 'run.start', params: changes(draft, session.variant.params, locked) }))}
              onPause={() => void act(() => send({ type: 'run.pause' }))}
              onResume={() => void act(() => send({ type: 'run.resume' }))}
              onStop={() => void act(() => send({ type: 'run.stop' }))}
              onReset={() => void act(() => send({ type: 'run.reset', params: changes(draft, run?.params ?? {}, locked) }))}
            />
            {pendingReset && <p className="text-sm text-amber-700 dark:text-amber-400">{t('workspace.pendingReset')}</p>}
            {error !== null && <Notice tone="error">{controlErrorMessage(error, t)}</Notice>}
          </Card>

          <Card>
            {hello && plugin ? (
              <LiveChart
                twinKey={session.twin.key}
                signals={hello.signals}
                colors={plugin.signalColors}
                defaultSignals={plugin.defaultSignals}
              />
            ) : (
              <div className="h-[250px]" />
            )}
          </Card>
        </div>

        <aside className="space-y-4">
          <Card>
            <h2 className="mb-3 font-semibold">{t('workspace.parameters')}</h2>
            <ParamControls
              twin={session.twin}
              values={draft}
              runParams={run?.params ?? null}
              locked={locked}
              live={live}
              runActive={run !== null}
              canControl={canControl}
              onChange={onParamChange}
            />
          </Card>
          <Card>
            <h2 className="mb-3 font-semibold">{t('workspace.results')}</h2>
            <MetricsPanel summary={summary} runs={session.runs} />
          </Card>
          <Card>
            <TaskPanel
              session={session}
              canEdit={isOwner && session.status === 'active'}
              onSubmitted={(submission) => {
                queryClient.setQueryData(queryKeys.submission(submission.id), submission)
                void queryClient.invalidateQueries({ queryKey: queryKeys.session(session.id) })
                void queryClient.invalidateQueries({ queryKey: queryKeys.assignments })
                navigate(`/submissions/${submission.id}`)
              }}
            />
          </Card>
        </aside>
      </div>
      {isOwner && session.tutor_mode !== 'off' && (
        <TutorDrawer
          session={session}
          run={run}
          params={draft}
          canApply={canControl}
          onApply={applyProposal}
        />
      )}
    </LiveFeedContext.Provider>
  )
}
