import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { downloadFile } from '../../api/client.ts'
import type { SessionOut } from '../../api/types.ts'
import { formatNumber } from '../../lib/format.ts'
import type { RunSummaryMessage } from '../../realtime/protocol.ts'

const DIGITS: Record<string, number> = { period_s: 4, decay_ratio: 4, log_decrement: 4, energy_loss_pct: 2 }

function MetricList({ metrics }: { metrics: Record<string, unknown> }) {
  const { t, i18n } = useTranslation()
  const entries = Object.entries(metrics)
  if (!entries.length) return <p className="text-sm text-slate-500">{t('workspace.noMetrics')}</p>
  return (
    <dl className="space-y-1 text-sm">
      {entries.map(([name, value]) => (
        <div key={name} className="flex justify-between gap-3">
          <dt className="text-slate-600 dark:text-slate-400">{t(`metrics.${name}`, { defaultValue: name })}</dt>
          <dd className="font-medium tabular-nums">
            {typeof value === 'number' ? formatNumber(value, i18n.language, DIGITS[name] ?? 4) : '—'}
          </dd>
        </div>
      ))}
    </dl>
  )
}

/** Results of the latest run and the list of all runs of this attempt (with CSV export). */
export function MetricsPanel({
  summary,
  runs,
}: {
  summary: RunSummaryMessage | null
  runs: SessionOut['runs']
}) {
  const { t, i18n } = useTranslation()
  const [downloadError, setDownloadError] = useState<string | null>(null)
  const finished = runs.filter((r) => r.status === 'stopped' || r.status === 'failed')
  const latest = summary ?? (finished.length ? { metrics: finished.at(-1)!.metrics ?? {} } : null)

  async function download(runId: string, number: number) {
    setDownloadError(null)
    try {
      await downloadFile(`/api/runs/${runId}/telemetry.csv`, `run-${number}.csv`)
    } catch {
      setDownloadError(t('workspace.downloadError'))
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h3 className="mb-2 text-sm font-semibold">{t('workspace.lastRun')}</h3>
        {latest ? <MetricList metrics={latest.metrics} /> : <p className="text-sm text-slate-500">{t('workspace.noRunsYet')}</p>}
        {summary?.status === 'failed' && (
          <p className="mt-2 text-sm text-red-700 dark:text-red-400">{t('workspace.runFailed')}</p>
        )}
      </div>
      {finished.length > 0 && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">{t('workspace.runs')}</h3>
          <ul className="space-y-1 text-sm">
            {finished.map((run, i) => (
              <li key={run.id} className="flex items-center justify-between gap-2">
                <span>
                  {t('workspace.runNumber', { number: i + 1 })}
                  {typeof run.metrics?.period_s === 'number' && (
                    <span className="text-slate-500 dark:text-slate-400">
                      {' · T = '}
                      {formatNumber(run.metrics.period_s, i18n.language, 4)} {t('units.s')}
                    </span>
                  )}
                </span>
                <button
                  type="button"
                  className="text-xs text-blue-700 hover:underline dark:text-blue-400"
                  onClick={() => void download(run.id, i + 1)}
                >
                  CSV
                </button>
              </li>
            ))}
          </ul>
          {downloadError && <p className="mt-1 text-xs text-red-700 dark:text-red-400">{downloadError}</p>}
        </div>
      )}
    </div>
  )
}
