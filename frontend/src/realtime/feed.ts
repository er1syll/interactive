import { createContext, useContext } from 'react'

import { SignalBuffer } from './buffer.ts'
import { Playback } from './playback.ts'
import type { FrameData } from './protocol.ts'

/**
 * The live data of one workspace: frames in a ring buffer plus the playback clock.
 * Not React state: the scene, chart and readouts read it in their own animation
 * loops, so 30 frames/s never cause React re-renders.
 */
export class LiveFeed {
  buffer = new SignalBuffer([])
  readonly playback = new Playback()
  private lastWallMs = -1
  private lastTime = 0

  setSignals(names: string[]): void {
    const same =
      names.length === this.buffer.names.length && names.every((n, i) => n === this.buffer.names[i])
    if (!same) this.buffer = new SignalBuffer(names)
  }

  clear(t = 0): void {
    this.buffer.clear()
    this.playback.reset(t)
    this.lastWallMs = -1
  }

  push(frame: FrameData, wallMs: number): void {
    this.buffer.push(frame)
    this.playback.onFrame(frame.t, wallMs)
  }

  /** Simulation time to draw now (advanced at most once per wall timestamp). */
  now(wallMs: number = performance.now()): number {
    if (wallMs !== this.lastWallMs) {
      this.lastWallMs = wallMs
      this.lastTime = this.playback.advance(wallMs, this.buffer.latestT())
    }
    return this.lastTime
  }

  /** Interpolated value of a signal at the current playback time. */
  value(name: string, fallback: number | null = null): number | null {
    if (this.buffer.size === 0) return fallback
    return this.buffer.sample(name, this.now()) ?? fallback
  }
}

export const LiveFeedContext = createContext<LiveFeed | null>(null)

export function useLiveFeed(): LiveFeed {
  const feed = useContext(LiveFeedContext)
  if (!feed) throw new Error('useLiveFeed() outside <LiveFeedContext.Provider>')
  return feed
}
