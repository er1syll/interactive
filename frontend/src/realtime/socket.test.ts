import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ServerMessage } from './protocol.ts'
import { ControlError, type ConnectionState, TwinSocket } from './socket.ts'

class FakeWebSocket {
  static instances: FakeWebSocket[] = []
  readyState = 0
  sent: Record<string, unknown>[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  readonly url: string

  constructor(url: string) {
    this.url = url
    FakeWebSocket.instances.push(this)
  }

  send(data: string) {
    this.sent.push(JSON.parse(data) as Record<string, unknown>)
  }

  close(code = 1000) {
    this.readyState = 3
    this.onclose?.({ code })
  }

  // test helpers
  open() {
    this.readyState = 1
    this.onopen?.()
  }

  serverSends(message: object) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }

  drop(code: number) {
    this.readyState = 3
    this.onclose?.({ code })
  }
}

const HELLO = { type: 'hello', run: null }

function makeSocket(overrides: { renewToken?: () => Promise<boolean> } = {}) {
  const states: ConnectionState[] = []
  const messages: ServerMessage[] = []
  const socket = new TwinSocket({
    url: 'ws://test/ws/sessions/1',
    getToken: () => 'token-1',
    renewToken: overrides.renewToken ?? (() => Promise.resolve(false)),
    onMessage: (m) => messages.push(m),
    onState: (s) => states.push(s),
    WebSocketImpl: FakeWebSocket as unknown as typeof WebSocket,
    ackTimeoutMs: 1000,
  })
  return { socket, states, messages }
}

const last = () => FakeWebSocket.instances.at(-1)!

describe('TwinSocket', () => {
  beforeEach(() => {
    FakeWebSocket.instances = []
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('authenticates with the first message and becomes ready on hello', () => {
    const { socket, states, messages } = makeSocket()
    socket.connect()
    last().open()
    expect(last().sent[0]).toEqual({ type: 'auth', token: 'token-1' })
    last().serverSends(HELLO)
    expect(states).toEqual(['connecting', 'ready'])
    expect(messages[0]?.type).toBe('hello')
  })

  it('settles requests with ack or error, and passes events through', async () => {
    const { socket, messages } = makeSocket()
    socket.connect()
    last().open()
    last().serverSends(HELLO)

    const started = socket.send({ type: 'run.start' })
    const req = last().sent[1]!.req
    last().serverSends({ type: 'run.started', run_id: 'r', params: {}, t: 0 })
    last().serverSends({ type: 'ack', req })
    await expect(started).resolves.toBeUndefined()

    const locked = socket.send({ type: 'control.set', params: { L: 2 } })
    const req2 = last().sent[2]!.req
    last().serverSends({ type: 'error', req: req2, code: 'param_locked', message: 'L is fixed' })
    await expect(locked).rejects.toMatchObject({ code: 'param_locked' })

    expect(messages.map((m) => m.type)).toEqual(['hello', 'run.started']) // acks are not events
  })

  it('rejects when not connected and when the server never answers', async () => {
    const { socket } = makeSocket()
    await expect(socket.send({ type: 'run.stop' })).rejects.toBeInstanceOf(ControlError)
    socket.connect()
    last().open()
    const pending = socket.send({ type: 'run.stop' })
    vi.advanceTimersByTime(1001)
    await expect(pending).rejects.toMatchObject({ code: 'timeout' })
  })

  it('reconnects with growing delays after a network drop', () => {
    const { socket, states } = makeSocket()
    socket.connect()
    last().open()
    last().drop(1006)
    expect(states.at(-1)).toBe('reconnecting')
    vi.advanceTimersByTime(499)
    expect(FakeWebSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(FakeWebSocket.instances).toHaveLength(2)
    last().drop(1006)
    vi.advanceTimersByTime(999)
    expect(FakeWebSocket.instances).toHaveLength(2)
    vi.advanceTimersByTime(1)
    expect(FakeWebSocket.instances).toHaveLength(3) // 0.5 s, then 1 s
  })

  it('gives up on "not found" without retrying', () => {
    const { socket, states } = makeSocket()
    socket.connect()
    last().open()
    last().drop(4404)
    vi.advanceTimersByTime(60_000)
    expect(states.at(-1)).toBe('failed')
    expect(FakeWebSocket.instances).toHaveLength(1)
  })

  it('renews the token once on 4401, then reconnects', async () => {
    const renewToken = vi.fn(() => Promise.resolve(true))
    const { socket } = makeSocket({ renewToken })
    socket.connect()
    last().open()
    last().drop(4401)
    await vi.waitFor(() => expect(FakeWebSocket.instances).toHaveLength(2))
    expect(renewToken).toHaveBeenCalledOnce()
  })

  it('does not reconnect after close()', () => {
    const { socket, states } = makeSocket()
    socket.connect()
    last().open()
    socket.close()
    vi.advanceTimersByTime(60_000)
    expect(states.at(-1)).toBe('closed')
    expect(FakeWebSocket.instances).toHaveLength(1)
  })

  it('fails pending requests when the connection drops', async () => {
    const { socket } = makeSocket()
    socket.connect()
    last().open()
    const pending = socket.send({ type: 'run.pause' })
    last().drop(1006)
    await expect(pending).rejects.toMatchObject({ code: 'disconnected' })
  })
})
