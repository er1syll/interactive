import type { ClientMessage, ServerMessage } from './protocol.ts'

/**
 * WebSocket client for one lab session.
 *
 * - Sends ``auth`` as the first message (the token never goes in the URL).
 * - ``send()`` returns a promise settled by the server's ``ack`` / ``error``.
 * - Reconnects with backoff (0.5 s → 8 s) after network drops; renews the access
 *   token once on 4401; gives up on 4400/4404/4409 (nothing a retry would fix).
 */

export type ConnectionState = 'connecting' | 'ready' | 'reconnecting' | 'closed' | 'failed'

export class ControlError extends Error {
  readonly code: string
  constructor(code: string, message: string) {
    super(message)
    this.name = 'ControlError'
    this.code = code
  }
}

const OPEN = 1
const FATAL_CODES = new Set([4400, 4404, 4409])
const UNAUTHORIZED = 4401
const MAX_BACKOFF_MS = 8000

interface Pending {
  resolve: () => void
  reject: (error: ControlError) => void
  timer: ReturnType<typeof setTimeout>
}

export interface SocketOptions {
  url: string
  getToken: () => string | null
  renewToken: () => Promise<boolean>
  onMessage: (message: ServerMessage) => void
  onState: (state: ConnectionState, closeCode?: number) => void
  WebSocketImpl?: typeof WebSocket
  ackTimeoutMs?: number
}

export class TwinSocket {
  private ws: WebSocket | null = null
  private readonly pending = new Map<string, Pending>()
  private attempts = 0
  private requestSeq = 0
  private stopped = false
  private renewedToken = false
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null
  private readonly opts: SocketOptions

  constructor(opts: SocketOptions) {
    this.opts = opts
  }

  connect(): void {
    this.stopped = false
    this.open()
  }

  close(): void {
    this.stopped = true
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer)
    this.ws?.close(1000)
  }

  get isOpen(): boolean {
    return this.ws?.readyState === OPEN
  }

  send(message: ClientMessage): Promise<void> {
    const ws = this.ws
    if (!ws || ws.readyState !== OPEN) {
      return Promise.reject(new ControlError('not_connected', 'Not connected'))
    }
    const req = `r${++this.requestSeq}`
    return new Promise<void>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(req)
        reject(new ControlError('timeout', 'No answer from the server'))
      }, this.opts.ackTimeoutMs ?? 5000)
      this.pending.set(req, { resolve, reject, timer })
      ws.send(JSON.stringify({ ...message, req }))
    })
  }

  private open(): void {
    this.opts.onState(this.attempts === 0 ? 'connecting' : 'reconnecting')
    const Impl = this.opts.WebSocketImpl ?? WebSocket
    const ws = new Impl(this.opts.url)
    this.ws = ws
    ws.onopen = () => ws.send(JSON.stringify({ type: 'auth', token: this.opts.getToken() ?? '' }))
    ws.onmessage = (event: MessageEvent) => this.receive(String(event.data))
    ws.onclose = (event: CloseEvent) => {
      if (this.ws === ws) void this.handleClose(event.code)
    }
  }

  private receive(data: string): void {
    let message: ServerMessage
    try {
      message = JSON.parse(data) as ServerMessage
    } catch {
      return
    }
    if (message.type === 'hello') {
      this.attempts = 0
      this.renewedToken = false
      this.opts.onState('ready')
    }
    if ((message.type === 'ack' || message.type === 'error' || message.type === 'pong') && message.req) {
      const pending = this.pending.get(message.req)
      if (pending) {
        this.pending.delete(message.req)
        clearTimeout(pending.timer)
        if (message.type === 'error') pending.reject(new ControlError(message.code, message.message))
        else pending.resolve()
        return // answered a request: not an event for the UI
      }
    }
    this.opts.onMessage(message)
  }

  private async handleClose(code: number): Promise<void> {
    this.ws = null
    for (const [req, pending] of this.pending) {
      clearTimeout(pending.timer)
      pending.reject(new ControlError('disconnected', 'Connection lost'))
      this.pending.delete(req)
    }
    if (this.stopped) {
      this.opts.onState('closed', code)
      return
    }
    if (FATAL_CODES.has(code)) {
      this.opts.onState('failed', code)
      return
    }
    if (code === UNAUTHORIZED) {
      if (!this.renewedToken && (await this.opts.renewToken())) {
        this.renewedToken = true
        this.open()
        return
      }
      this.opts.onState('failed', code)
      return
    }
    const delay = Math.min(MAX_BACKOFF_MS, 500 * 2 ** this.attempts)
    this.attempts += 1
    this.opts.onState('reconnecting', code)
    this.reconnectTimer = setTimeout(() => {
      if (!this.stopped) this.open()
    }, delay)
  }
}

export function sessionSocketUrl(sessionId: string, location: Location = window.location): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${location.host}/ws/sessions/${sessionId}`
}
