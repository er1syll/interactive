import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { createKeyedThrottle } from './throttle.ts'

describe('createKeyedThrottle', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('sends the first value at once and the last one of a burst later', () => {
    const fn = vi.fn()
    const throttled = createKeyedThrottle<number>(fn, 100)
    throttled('b', 0.01)
    throttled('b', 0.02)
    throttled('b', 0.03)
    expect(fn.mock.calls).toEqual([['b', 0.01]])
    vi.advanceTimersByTime(100)
    expect(fn.mock.calls).toEqual([
      ['b', 0.01],
      ['b', 0.03],
    ])
  })

  it('keeps keys independent', () => {
    const fn = vi.fn()
    const throttled = createKeyedThrottle<number>(fn, 100)
    throttled('a', 1)
    throttled('b', 2)
    expect(fn).toHaveBeenCalledTimes(2)
  })

  it('cancel drops pending calls', () => {
    const fn = vi.fn()
    const throttled = createKeyedThrottle<number>(fn, 100)
    throttled('b', 1)
    throttled('b', 2)
    throttled.cancel()
    vi.advanceTimersByTime(1000)
    expect(fn).toHaveBeenCalledTimes(1)
  })
})
