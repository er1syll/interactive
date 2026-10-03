import { Line } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { BufferAttribute, BufferGeometry, type Group, Line as ThreeLine, LineBasicMaterial } from 'three'

import { useLiveFeed } from '../../realtime/feed.ts'
import type { SceneProps } from '../types.ts'
import { bobPosition, pendulumShape } from './geometry.ts'

const TRAIL_POINTS = 90

/** 3D pendulum: support, pivot, string, bob and a fading trail of the bob's path. */
export function PendulumScene({ params, running }: SceneProps) {
  const feed = useLiveFeed()
  const { L, bobRadius, idleTheta } = pendulumShape(params)
  const arm = useRef<Group>(null)
  const trail = useRef({ points: new Float32Array(TRAIL_POINTS * 3), count: 0, lastT: -1 })

  const trailLine = useMemo(() => {
    const geometry = new BufferGeometry()
    geometry.setAttribute('position', new BufferAttribute(new Float32Array(TRAIL_POINTS * 3), 3))
    geometry.setDrawRange(0, 0)
    const material = new LineBasicMaterial({ color: '#3b82f6', transparent: true, opacity: 0.45 })
    return new ThreeLine(geometry, material)
  }, [])
  const trailGeometry = trailLine.geometry

  useFrame(() => {
    const t = feed.now()
    const theta = feed.value('theta', idleTheta) ?? idleTheta
    if (arm.current) arm.current.rotation.z = theta

    const state = trail.current
    if (feed.buffer.size === 0 || t < state.lastT - 1e-6) state.count = 0 // a new run started
    if (running && t !== state.lastT) {
      const [x, y] = bobPosition(L, theta)
      state.points.copyWithin(3, 0, (TRAIL_POINTS - 1) * 3) // newest first
      state.points.set([x, y, 0], 0)
      state.count = Math.min(state.count + 1, TRAIL_POINTS)
      const position = trailGeometry.getAttribute('position') as BufferAttribute
      ;(position.array as Float32Array).set(state.points)
      position.needsUpdate = true
      trailGeometry.setDrawRange(0, state.count)
    }
    state.lastT = t
  })

  return (
    <>
      <ambientLight intensity={0.7} />
      <directionalLight position={[2, 3, 4]} intensity={1.4} />

      {/* support beam and pivot */}
      <mesh position={[0, 0.03, 0]}>
        <boxGeometry args={[Math.max(0.5, L * 0.6), 0.04, 0.12]} />
        <meshStandardMaterial color="#64748b" roughness={0.6} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.02, 0.02, 0.08, 24]} />
        <meshStandardMaterial color="#334155" metalness={0.5} roughness={0.3} />
      </mesh>

      {/* vertical reference line: theta = 0 */}
      <Line points={[[0, 0, -0.01], [0, -L * 1.12, -0.01]]} color="#94a3b8" lineWidth={1} dashed dashSize={0.04} gapSize={0.03} />

      {/* trail of the bob */}
      <primitive object={trailLine} />

      {/* the swinging part */}
      <group ref={arm} rotation={[0, 0, idleTheta]}>
        <mesh position={[0, -L / 2, 0]}>
          <cylinderGeometry args={[0.005, 0.005, L, 8]} />
          <meshStandardMaterial color="#cbd5e1" />
        </mesh>
        <mesh position={[0, -L, 0]}>
          <sphereGeometry args={[bobRadius, 40, 40]} />
          <meshStandardMaterial color="#f59e0b" metalness={0.35} roughness={0.35} />
        </mesh>
      </group>
    </>
  )
}
