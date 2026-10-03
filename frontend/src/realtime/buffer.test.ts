import { describe, expect, it } from 'vitest'

import { SignalBuffer } from './buffer.ts'

const frame = (t: number) => ({ t, v: { theta: t * 10, omega: -t } })

describe('SignalBuffer', () => {
  it('stores frames and reports the latest', () => {
    const buffer = new SignalBuffer(['theta', 'omega'], 10)
    expect(buffer.latestT()).toBeNull()
    buffer.push(frame(0))
    buffer.push(frame(0.5))
    expect(buffer.size).toBe(2)
    expect(buffer.latestT()).toBe(0.5)
    expect(buffer.latest('theta')).toBe(5)
  })

  it('interpolates between samples and clamps outside', () => {
    const buffer = new SignalBuffer(['theta'], 10)
    buffer.push(frame(1))
    buffer.push(frame(2))
    expect(buffer.sample('theta', 1.25)).toBeCloseTo(12.5)
    expect(buffer.sample('theta', 0)).toBe(10)
    expect(buffer.sample('theta', 5)).toBe(20)
    expect(buffer.sample('nope', 1)).toBeNull()
  })

  it('wraps around, keeping the newest samples in order', () => {
    const buffer = new SignalBuffer(['theta', 'omega'], 4)
    for (let i = 0; i < 10; i++) buffer.push(frame(i))
    expect(buffer.size).toBe(4)
    const [t, theta] = buffer.window(['theta'], 100)
    expect(Array.from(t)).toEqual([6, 7, 8, 9])
    expect(Array.from(theta!)).toEqual([60, 70, 80, 90])
    expect(buffer.sample('theta', 7.5)).toBeCloseTo(75)
  })

  it('returns only the requested time window', () => {
    const buffer = new SignalBuffer(['theta'], 100)
    for (let i = 0; i <= 30; i++) buffer.push(frame(i))
    const [t] = buffer.window(['theta'], 5)
    expect(Array.from(t)).toEqual([25, 26, 27, 28, 29, 30])
  })

  it('clear empties it', () => {
    const buffer = new SignalBuffer(['theta'], 4)
    buffer.push(frame(1))
    buffer.clear()
    expect(buffer.size).toBe(0)
    expect(buffer.window(['theta'], 10)[0]).toHaveLength(0)
  })
})
