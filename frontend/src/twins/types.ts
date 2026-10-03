import type { ComponentType } from 'react'

import type { Params } from '../realtime/protocol.ts'

export interface SceneProps {
  /** Parameters to draw with: the running run's, or the ones set for the next run. */
  params: Params
  running: boolean
}

export interface CameraSetup {
  position: [number, number, number]
  target: [number, number, number]
  fov: number
}

/**
 * Everything the workspace needs to show one kind of twin. Controls are not here:
 * they are generated from the twin's parameter schema.
 */
export interface TwinPlugin {
  key: string
  /** React Three Fiber content (rendered inside <Canvas>). Reads the LiveFeed in useFrame. */
  Scene: ComponentType<SceneProps>
  /** SVG fallback for machines without WebGL. */
  Scene2D: ComponentType<SceneProps>
  /** Small live readout drawn over the viewport. */
  Hud: ComponentType<SceneProps>
  camera: (params: Params) => CameraSetup
  defaultSignals: string[]
  signalColors: Record<string, string>
}
