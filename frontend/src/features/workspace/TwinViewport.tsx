import { OrbitControls } from '@react-three/drei'
import { Canvas } from '@react-three/fiber'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Spinner } from '../../components/ui/Feedback.tsx'
import type { Params } from '../../realtime/protocol.ts'
import { twinPlugins } from '../../twins/registry.ts'
import type { TwinPlugin } from '../../twins/types.ts'

function webglAvailable(): boolean {
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'))
  } catch {
    return false
  }
}

export function useTwinPlugin(twinKey: string): TwinPlugin | null | undefined {
  // undefined = loading, null = unknown twin
  const [plugin, setPlugin] = useState<TwinPlugin | null | undefined>(undefined)
  useEffect(() => {
    const load = twinPlugins[twinKey]
    if (!load) {
      setPlugin(null)
      return
    }
    let active = true
    void load().then((p) => {
      if (active) setPlugin(p)
    })
    return () => {
      active = false
    }
  }, [twinKey])
  return plugin
}

export function TwinViewport({
  plugin,
  params,
  running,
}: {
  plugin: TwinPlugin
  params: Params
  running: boolean
}) {
  const { t } = useTranslation()
  const [hasWebgl] = useState(webglAvailable)
  const [mode, setMode] = useState<'3d' | '2d'>(hasWebgl ? '3d' : '2d')
  const camera = plugin.camera(params)
  const { Scene, Scene2D, Hud } = plugin

  return (
    <div className="relative aspect-[16/10] overflow-hidden rounded-xl border border-slate-200 bg-gradient-to-b from-slate-100 to-white dark:border-slate-800 dark:from-slate-900 dark:to-slate-950">
      {mode === '3d' ? (
        <Canvas
          key={`${camera.position.join()}`} // re-frame when the size changes (e.g. L)
          camera={{ position: camera.position, fov: camera.fov }}
          frameloop={running ? 'always' : 'demand'}
          dpr={[1, 2]}
          aria-label={t('workspace.viewport')}
        >
          <Scene params={params} running={running} />
          <OrbitControls
            target={camera.target}
            enablePan={false}
            minDistance={camera.position[2] * 0.5}
            maxDistance={camera.position[2] * 2}
          />
        </Canvas>
      ) : (
        <Scene2D params={params} running={running} />
      )}
      <Hud params={params} running={running} />
      {hasWebgl && (
        <button
          type="button"
          onClick={() => setMode(mode === '3d' ? '2d' : '3d')}
          className="absolute bottom-3 right-3 rounded-md bg-white/80 px-2 py-1 text-xs font-medium shadow-sm backdrop-blur hover:bg-white dark:bg-slate-900/80 dark:hover:bg-slate-900"
        >
          {mode === '3d' ? t('workspace.view2d') : t('workspace.view3d')}
        </button>
      )}
    </div>
  )
}

export function ViewportPlaceholder({ unknownTwin = false }: { unknownTwin?: boolean }) {
  const { t } = useTranslation()
  return (
    <div className="flex aspect-[16/10] items-center justify-center rounded-xl border border-slate-200 text-sm text-slate-500 dark:border-slate-800">
      {unknownTwin ? t('workspace.unknownTwin') : <Spinner />}
    </div>
  )
}
