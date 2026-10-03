import { describe, expect, it } from 'vitest'

import { Playback } from './playback.ts'

/** Feed frames every 33 ms (sim time = rate × wall time) and step a 60 fps clock. */
function simulate(playback: Playback, rate: number, seconds: number) {
  const times: number[] = []
  let latest = 0
  let nextFrame = 0
  for (let now = 0; now <= seconds * 1000; now += 1000 / 60) {
    while (nextFrame <= now) {
      latest = (nextFrame / 1000) * rate
      playback.onFrame(latest, nextFrame)
      nextFrame += 33
    }
    times.push(playback.advance(now, latest))
  }
  return { times, latest }
}

describe('Playback', () => {
  it('runs slightly behind the stream and never ahead of it', () => {
    const playback = new Playback(0.07)
    playback.running = true
    const { times, latest } = simulate(playback, 1, 3)
    const last = times.at(-1)!
    expect(last).toBeLessThanOrEqual(latest)
    expect(latest - last).toBeGreaterThan(0.03)
    expect(latest - last).toBeLessThan(0.15)
  })

  it('moves forward smoothly (60 fps, no big steps back or forth)', () => {
    const playback = new Playback(0.07)
    playback.running = true
    const { times } = simulate(playback, 1, 3)
    const steps = times.slice(30).map((t, i, all) => (i ? t - all[i - 1]! : 1 / 60))
    for (const step of steps) {
      expect(step).toBeGreaterThanOrEqual(0)
      expect(step).toBeLessThan(0.04) // ~16.7 ms per frame, never a 33 ms jump
    }
  })

  it('learns a faster stream rate (e.g. ENGINE_TIME_SCALE=10)', () => {
    const playback = new Playback(0.07)
    playback.running = true
    simulate(playback, 10, 3)
    expect(playback.streamRate).toBeCloseTo(10, 0)
  })

  it('stops advancing when paused', () => {
    const playback = new Playback(0.07)
    playback.running = true
    simulate(playback, 1, 1)
    playback.running = false
    const frozen = playback.advance(5000, 1)
    expect(playback.advance(6000, 1)).toBeCloseTo(frozen, 2)
  })

  it('jumps after a big gap instead of gliding for seconds', () => {
    const playback = new Playback(0.07)
    playback.running = true
    playback.advance(0, 0)
    expect(playback.advance(16, 20)).toBeCloseTo(20 - 0.07, 1)
  })
})
