import { useEffect, useRef } from 'react'

import { useLiveFeed } from '../../realtime/feed.ts'
import type { SceneProps } from '../types.ts'
import { bobPosition, pendulumShape } from './geometry.ts'

/** SVG pendulum for machines without WebGL: same motion, drawn flat. */
export function PendulumScene2D({ params }: SceneProps) {
  const feed = useLiveFeed()
  const { L, bobRadius, idleTheta } = pendulumShape(params)
  const rod = useRef<SVGLineElement>(null)
  const bob = useRef<SVGCircleElement>(null)

  useEffect(() => {
    let frame = 0
    const draw = () => {
      frame = requestAnimationFrame(draw)
      const theta = feed.value('theta', idleTheta) ?? idleTheta
      const [x, y] = bobPosition(L, theta)
      rod.current?.setAttribute('x2', String(x))
      rod.current?.setAttribute('y2', String(-y))
      bob.current?.setAttribute('cx', String(x))
      bob.current?.setAttribute('cy', String(-y))
    }
    draw()
    return () => cancelAnimationFrame(frame)
  }, [feed, L, idleTheta])

  const pad = 0.2 * L
  return (
    <svg
      viewBox={`${-L - pad} ${-pad} ${2 * (L + pad)} ${L + 2 * pad}`}
      className="h-full w-full"
      role="img"
      aria-label="pendulum"
    >
      <line x1={-L * 0.3} y1={0} x2={L * 0.3} y2={0} stroke="#64748b" strokeWidth={L * 0.025} />
      <line x1={0} y1={0} x2={0} y2={L * 1.1} stroke="#94a3b8" strokeWidth={L * 0.004} strokeDasharray={`${L * 0.03} ${L * 0.02}`} />
      <line ref={rod} x1={0} y1={0} x2={0} y2={L} stroke="#94a3b8" strokeWidth={L * 0.008} />
      <circle ref={bob} cx={0} cy={L} r={bobRadius} fill="#f59e0b" />
    </svg>
  )
}
