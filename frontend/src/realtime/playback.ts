/**
 * Playback clock: turns ~30 frames/s with network jitter into smooth 60 fps motion.
 *
 * It runs a little behind the newest frame (``delayS`` wall seconds) and advances
 * at the stream's measured rate (simulation seconds per wall second: 1 in real
 * time, more if the server speeds simulations up). Every animation frame it is
 * nudged toward its target, so jitter is smoothed instead of shown; big gaps (the
 * first frame, a reconnect) make it jump.
 */
export class Playback {
  delayS: number
  private simT = 0
  private lastWallMs: number | null = null
  private rate = 1
  private lastFrame: { t: number; wallMs: number } | null = null
  running = false

  constructor(delayS = 0.07) {
    this.delayS = delayS
  }

  get time(): number {
    return this.simT
  }

  get streamRate(): number {
    return this.rate
  }

  reset(t = 0): void {
    this.simT = t
    this.lastWallMs = null
    this.lastFrame = null
  }

  /** Call for every frame received, with its arrival time. */
  onFrame(t: number, wallMs: number): void {
    const last = this.lastFrame
    if (last && t > last.t && wallMs > last.wallMs) {
      const measured = (t - last.t) / ((wallMs - last.wallMs) / 1000)
      if (Number.isFinite(measured)) {
        this.rate = Math.min(1000, Math.max(0.01, this.rate * 0.9 + measured * 0.1))
      }
    }
    this.lastFrame = { t, wallMs }
  }

  /** Simulation time to draw at wall time ``nowMs``, given the newest frame's time. */
  advance(nowMs: number, latestT: number | null): number {
    const dt = this.lastWallMs === null ? 0 : Math.max(0, (nowMs - this.lastWallMs) / 1000)
    this.lastWallMs = nowMs
    if (latestT === null) return this.simT
    if (this.running) this.simT += dt * this.rate

    const target = Math.max(0, latestT - this.delayS * this.rate)
    const error = target - this.simT
    if (Math.abs(error) > 0.5 * Math.max(1, this.rate)) {
      this.simT = target // too far off to glide: jump
    } else {
      this.simT += error * Math.min(1, dt * 5)
    }
    this.simT = Math.min(Math.max(this.simT, 0), latestT)
    return this.simT
  }
}
