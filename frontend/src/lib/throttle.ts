/**
 * Call ``fn`` at most once per ``intervalMs`` per key. The last call in a burst
 * always goes through (trailing), so a slider's final position is never lost.
 */
export function createKeyedThrottle<T>(fn: (key: string, value: T) => void, intervalMs: number) {
  const state = new Map<string, { last: number; timer: ReturnType<typeof setTimeout> | null; value: T }>()

  const call = (key: string, value: T) => {
    const now = Date.now()
    const entry = state.get(key) ?? { last: 0, timer: null, value }
    entry.value = value
    state.set(key, entry)
    const wait = entry.last + intervalMs - now
    if (wait <= 0 && !entry.timer) {
      entry.last = now
      fn(key, value)
      return
    }
    if (!entry.timer) {
      entry.timer = setTimeout(() => {
        entry.timer = null
        entry.last = Date.now()
        fn(key, entry.value)
      }, Math.max(wait, 0))
    }
  }

  call.cancel = () => {
    for (const entry of state.values()) if (entry.timer) clearTimeout(entry.timer)
    state.clear()
  }
  return call
}
