import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '../stores/authStore.ts'
import { useLiveStore } from '../stores/liveStore.ts'
import { STUDENT } from '../test/fixtures.ts'
import type { LiveFeed } from './feed.ts'
import { useTwinSession } from './useTwinSession.ts'

class FakeWebSocket {
  static last: FakeWebSocket | null = null
  readyState = 0
  sent: unknown[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  constructor() {
    FakeWebSocket.last = this
  }
  send(data: string) {
    this.sent.push(JSON.parse(data))
  }
  close() {
    this.readyState = 3
  }
  receive(message: object) {
    act(() => this.onmessage?.({ data: JSON.stringify(message) }))
  }
}

const SIGNALS = ['theta', 'omega', 'Ek', 'Ep', 'E'].map((name) => ({ name, unit: '', label: name }))
const frame = (t: number, theta: number) => ({ t, v: { theta, omega: 0, Ek: 0, Ep: 1, E: 1 } })

function mount(onChanged = vi.fn()) {
  let feed: LiveFeed | null = null
  function Probe() {
    feed = useTwinSession('session-1', onChanged).feed
    return null
  }
  render(<Probe />)
  const ws = FakeWebSocket.last!
  act(() => {
    ws.readyState = 1
    ws.onopen?.()
  })
  return { ws, feed: () => feed!, onChanged }
}

describe('useTwinSession', () => {
  beforeEach(() => {
    vi.stubGlobal('WebSocket', FakeWebSocket)
    useAuthStore.setState({ status: 'authenticated', token: 'tok', user: STUDENT })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('authenticates and draws a paused run right after (re)connecting', () => {
    const { ws, feed } = mount()
    expect(ws.sent[0]).toEqual({ type: 'auth', token: 'tok' })

    ws.receive({
      type: 'hello',
      signals: SIGNALS,
      can_control: true,
      live: ['b'],
      locked: ['L'],
      params: {},
      run: { run_id: 'r1', status: 'paused', t: 3.1, params: { L: 1.1 }, frame: frame(3.1, -0.17) },
    })

    expect(useLiveStore.getState().connection).toBe('ready')
    expect(useLiveStore.getState().run).toEqual({ id: 'r1', status: 'paused', params: { L: 1.1 } })
    expect(feed().buffer.size).toBe(1)
    expect(feed().buffer.latest('theta')).toBeCloseTo(-0.17)
    expect(feed().playback.running).toBe(false)
  })

  it('follows a run: start, frames, live change, pause, summary', () => {
    const { ws, feed, onChanged } = mount()
    ws.receive({ type: 'hello', signals: SIGNALS, can_control: true, live: [], locked: [], params: {}, run: null })

    ws.receive({ type: 'run.started', run_id: 'r2', params: { b: 0 }, t: 0 })
    ws.receive({ type: 'frames', run_id: 'r2', seq: 1, frames: [frame(0, 0.17)] })
    ws.receive({ type: 'frames', run_id: 'r2', seq: 2, frames: [frame(0.033, 0.16)] })
    expect(feed().buffer.size).toBe(2)
    expect(feed().playback.running).toBe(true)

    ws.receive({ type: 'run.params', run_id: 'r2', params: { b: 0.1 }, changed: { b: 0.1 }, t: 0.1 })
    expect(useLiveStore.getState().run?.params.b).toBe(0.1)

    ws.receive({ type: 'run.status', run_id: 'r2', status: 'paused', t: 0.1 })
    expect(useLiveStore.getState().run?.status).toBe('paused')
    expect(feed().playback.running).toBe(false)

    ws.receive({ type: 'run.summary', run_id: 'r2', status: 'stopped', t: 0.1, metrics: {}, error: null })
    expect(useLiveStore.getState().run).toBeNull()
    expect(useLiveStore.getState().summary?.run_id).toBe('r2')
    expect(onChanged).toHaveBeenCalledOnce()
  })

  it('a submitted session becomes read-only in every tab', () => {
    const { ws, feed, onChanged } = mount()
    ws.receive({ type: 'hello', signals: SIGNALS, can_control: true, live: [], locked: [], params: {}, run: null })
    ws.receive({ type: 'run.started', run_id: 'r3', params: {}, t: 0 })

    ws.receive({ type: 'session.closed', status: 'graded' })

    expect(useLiveStore.getState().hello?.can_control).toBe(false)
    expect(useLiveStore.getState().run).toBeNull()
    expect(feed().playback.running).toBe(false)
    expect(onChanged).toHaveBeenCalledOnce()
  })

  it('a new run clears the previous run\'s frames', () => {
    const { ws, feed } = mount()
    ws.receive({ type: 'hello', signals: SIGNALS, can_control: true, live: [], locked: [], params: {}, run: null })
    ws.receive({ type: 'run.started', run_id: 'a', params: {}, t: 0 })
    ws.receive({ type: 'frames', run_id: 'a', seq: 1, frames: [frame(5, 0.1)] })
    ws.receive({ type: 'run.started', run_id: 'b', params: {}, t: 0 })
    expect(feed().buffer.size).toBe(0)
  })
})
