import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'

import { useLiveFeed } from '../../realtime/feed.ts'
import type { SceneProps } from '../types.ts'
import { DEG, pendulumShape } from './geometry.ts'

/**
 * Live readout over the viewport: time, angle and how energy splits between
 * kinetic and potential. Updated straight in the DOM ~20 times a second.
 */
export function PendulumHud({ params }: SceneProps) {
  const { t, i18n } = useTranslation()
  const feed = useLiveFeed()
  const { idleTheta } = pendulumShape(params)
  const timeRef = useRef<HTMLSpanElement>(null)
  const angleRef = useRef<HTMLSpanElement>(null)
  const kineticRef = useRef<HTMLDivElement>(null)
  const potentialRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const number = new Intl.NumberFormat(i18n.language, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    })
    let frame = 0
    let last = 0
    const draw = (now: number) => {
      frame = requestAnimationFrame(draw)
      if (now - last < 50) return
      last = now
      const live = feed.buffer.size > 0
      const theta = feed.value('theta', idleTheta) ?? idleTheta
      if (timeRef.current) timeRef.current.textContent = live ? `${number.format(feed.now())} ${t('units.s')}` : '—'
      if (angleRef.current) angleRef.current.textContent = `${number.format(theta / DEG)}°`
      const ek = feed.value('Ek') ?? 0
      const ep = feed.value('Ep') ?? 0
      const total = ek + ep
      if (kineticRef.current) kineticRef.current.style.width = total > 0 ? `${(100 * ek) / total}%` : '0%'
      if (potentialRef.current) potentialRef.current.style.width = total > 0 ? `${(100 * ep) / total}%` : '0%'
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [feed, idleTheta, i18n.language, t])

  return (
    <div className="pointer-events-none absolute left-3 top-3 w-44 rounded-lg bg-white/80 p-2.5 text-xs shadow-sm backdrop-blur dark:bg-slate-900/80">
      <div className="flex justify-between">
        <span className="text-slate-500 dark:text-slate-400">t</span>
        <span ref={timeRef} className="font-mono tabular-nums">—</span>
      </div>
      <div className="flex justify-between">
        <span className="text-slate-500 dark:text-slate-400">θ</span>
        <span ref={angleRef} className="font-mono tabular-nums" />
      </div>
      <div className="mt-2 text-slate-500 dark:text-slate-400">{t('workspace.energy')}</div>
      <div className="mt-1 flex h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
        <div ref={kineticRef} className="bg-violet-500" style={{ width: '0%' }} />
        <div ref={potentialRef} className="bg-amber-500" style={{ width: '0%' }} />
      </div>
      <div className="mt-1 flex justify-between text-[10px] text-slate-500 dark:text-slate-400">
        <span>{t('workspace.kinetic')}</span>
        <span>{t('workspace.potential')}</span>
      </div>
    </div>
  )
}
