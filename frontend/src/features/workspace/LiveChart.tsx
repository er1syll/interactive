import 'uplot/dist/uPlot.min.css'

import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import uPlot from 'uplot'

import { useLiveFeed } from '../../realtime/feed.ts'
import type { SignalSpec } from '../../realtime/protocol.ts'

const WINDOW_S = 20
const HEIGHT = 220

function prefersDark(): boolean {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
}

/**
 * Scrolling chart of the last 20 s of simulation. Redraws from the ring buffer on
 * every second animation frame (~30 fps); React only re-renders it for toggles.
 */
export function LiveChart({
  twinKey,
  signals,
  colors,
  defaultSignals,
}: {
  twinKey: string
  signals: SignalSpec[]
  colors: Record<string, string>
  defaultSignals: string[]
}) {
  const { t } = useTranslation()
  const feed = useLiveFeed()
  const container = useRef<HTMLDivElement>(null)
  const plot = useRef<uPlot | null>(null)
  const [visible, setVisible] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(signals.map((s) => [s.name, defaultSignals.includes(s.name)])),
  )
  const [frozen, setFrozen] = useState(false)
  const frozenRef = useRef(frozen)
  frozenRef.current = frozen

  const label = (s: SignalSpec) =>
    `${t(`twins.${twinKey}.signals.${s.name}`, { defaultValue: s.label })}, ${t(`units.${s.unit}`, { defaultValue: s.unit })}`

  useEffect(() => {
    const element = container.current
    if (!element) return
    const dark = prefersDark()
    const axis = {
      stroke: dark ? '#94a3b8' : '#64748b',
      grid: { stroke: dark ? 'rgba(148,163,184,0.12)' : 'rgba(100,116,139,0.15)' },
      ticks: { stroke: dark ? 'rgba(148,163,184,0.2)' : 'rgba(100,116,139,0.25)' },
    }
    const names = signals.map((s) => s.name)
    const u = new uPlot(
      {
        width: element.clientWidth || 600,
        height: HEIGHT,
        scales: { x: { time: false } },
        legend: { show: false },
        cursor: { drag: { x: false, y: false } },
        series: [
          { label: 't' },
          ...signals.map((s) => ({
            label: label(s),
            stroke: colors[s.name] ?? '#64748b',
            width: 1.75,
            show: visible[s.name] ?? false,
            points: { show: false },
          })),
        ],
        axes: [{ ...axis, label: `t, ${t('units.s')}` }, { ...axis }],
      },
      [[], ...names.map(() => [])],
      element,
    )
    plot.current = u

    let frame = 0
    let tick = 0
    const draw = () => {
      frame = requestAnimationFrame(draw)
      if (frozenRef.current || ++tick % 2) return
      u.setData(feed.buffer.window(names, WINDOW_S) as uPlot.AlignedData, true)
    }
    frame = requestAnimationFrame(draw)
    const resize = new ResizeObserver(() => u.setSize({ width: element.clientWidth, height: HEIGHT }))
    resize.observe(element)
    return () => {
      cancelAnimationFrame(frame)
      resize.disconnect()
      u.destroy()
      plot.current = null
    }
    // Rebuild only when the set of signals changes; toggles go through setSeries.
  }, [feed, signals])

  function toggle(index: number, name: string) {
    const show = !visible[name]
    setVisible({ ...visible, [name]: show })
    plot.current?.setSeries(index + 1, { show })
  }

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
        {signals.map((s, i) => (
          <label key={s.name} className="flex cursor-pointer items-center gap-1.5">
            <input type="checkbox" checked={visible[s.name] ?? false} onChange={() => toggle(i, s.name)} />
            <span className="h-0.5 w-3 rounded" style={{ background: colors[s.name] ?? '#64748b' }} />
            {label(s)}
          </label>
        ))}
        <button
          type="button"
          onClick={() => setFrozen(!frozen)}
          className="ml-auto rounded-md px-2 py-0.5 font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          aria-pressed={frozen}
        >
          {frozen ? t('workspace.resumeChart') : t('workspace.pauseChart')}
        </button>
      </div>
      <div ref={container} className="w-full" aria-label={t('workspace.chart')} />
    </div>
  )
}
