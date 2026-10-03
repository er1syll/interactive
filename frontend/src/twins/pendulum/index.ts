import type { TwinPlugin } from '../types.ts'
import { PendulumHud } from './Hud.tsx'
import { PendulumScene } from './Scene.tsx'
import { PendulumScene2D } from './Scene2D.tsx'

export const plugin: TwinPlugin = {
  key: 'pendulum',
  Scene: PendulumScene,
  Scene2D: PendulumScene2D,
  Hud: PendulumHud,
  // Frame a full swing up to 90° either side, centred a bit below the pivot.
  camera: (params) => {
    const L = params.L ?? 1
    return { position: [0, -0.4 * L, 2.1 * L + 0.3], target: [0, -0.4 * L, 0], fov: 40 }
  },
  defaultSignals: ['theta', 'omega'],
  signalColors: {
    theta: '#2563eb',
    omega: '#ea580c',
    E: '#16a34a',
    Ek: '#8b5cf6',
    Ep: '#f59e0b',
  },
}
