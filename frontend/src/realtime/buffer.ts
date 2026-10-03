import type { FrameData } from './protocol.ts'

/**
 * Fixed-size ring buffer of a run's frames: one Float64Array for time and one
 * Float32Array per signal. Written by the socket handler, read by the 3D scene
 * and the chart directly — never through React state.
 */
export class SignalBuffer {
  readonly capacity: number
  readonly names: string[]
  readonly t: Float64Array
  readonly values: Record<string, Float32Array>
  private head = 0
  private count = 0

  constructor(names: string[], capacity = 18_000) {
    this.capacity = capacity
    this.names = names
    this.t = new Float64Array(capacity)
    this.values = Object.fromEntries(names.map((n) => [n, new Float32Array(capacity)]))
  }

  get size(): number {
    return this.count
  }

  clear(): void {
    this.head = 0
    this.count = 0
  }

  push(frame: FrameData): void {
    this.t[this.head] = frame.t
    for (const name of this.names) {
      const value = frame.v[name]
      this.values[name]![this.head] = value ?? Number.NaN
    }
    this.head = (this.head + 1) % this.capacity
    this.count = Math.min(this.count + 1, this.capacity)
  }

  /** Physical index of the i-th oldest sample. */
  private at(i: number): number {
    return (this.head - this.count + i + this.capacity) % this.capacity
  }

  latestT(): number | null {
    return this.count ? this.t[this.at(this.count - 1)]! : null
  }

  latest(name: string): number | null {
    return this.count ? this.values[name]![this.at(this.count - 1)]! : null
  }

  /** Value of ``name`` at simulation time ``time``, linearly interpolated. */
  sample(name: string, time: number): number | null {
    const series = this.values[name]
    if (!series || this.count === 0) return null
    const first = this.at(0)
    if (this.count === 1 || time <= this.t[first]!) return series[first]!
    const last = this.at(this.count - 1)
    if (time >= this.t[last]!) return series[last]!
    let lo = 0
    let hi = this.count - 1
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1
      if (this.t[this.at(mid)]! <= time) lo = mid
      else hi = mid
    }
    const a = this.at(lo)
    const b = this.at(hi)
    const span = this.t[b]! - this.t[a]!
    const k = span > 0 ? (time - this.t[a]!) / span : 0
    return series[a]! + (series[b]! - series[a]!) * k
  }

  /** The last ``seconds`` of data as arrays for the chart: [t, ...signals]. */
  window(names: string[], seconds: number): [Float64Array, ...Float32Array[]] {
    const end = this.latestT()
    if (end === null) return [new Float64Array(0), ...names.map(() => new Float32Array(0))]
    let start = this.count - 1
    while (start > 0 && end - this.t[this.at(start - 1)]! <= seconds) start--
    const n = this.count - start
    const t = new Float64Array(n)
    const columns = names.map(() => new Float32Array(n))
    for (let i = 0; i < n; i++) {
      const j = this.at(start + i)
      t[i] = this.t[j]!
      names.forEach((name, c) => {
        columns[c]![i] = this.values[name]?.[j] ?? Number.NaN
      })
    }
    return [t, ...columns]
  }
}
