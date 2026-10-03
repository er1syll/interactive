import type { TwinPlugin } from './types.ts'

/** Twin key (``twin_models.key``) → its plugin, loaded only when a workspace needs it. */
export const twinPlugins: Record<string, () => Promise<TwinPlugin>> = {
  pendulum: async () => (await import('./pendulum/index.ts')).plugin,
}
