import { useCallback, useEffect, useRef, useState } from 'react'

import { refreshSession } from '../api/client.ts'
import { useAuthStore } from '../stores/authStore.ts'
import { resetLiveStore, useLiveStore } from '../stores/liveStore.ts'
import { LiveFeed } from './feed.ts'
import type { ClientMessage, ServerMessage } from './protocol.ts'
import { ControlError, sessionSocketUrl, TwinSocket } from './socket.ts'

/**
 * Connect a workspace to /ws/sessions/{id}: frames go into the LiveFeed, run and
 * connection state into the live store. Returns the feed and a ``send`` function.
 * ``onSessionChanged`` runs when the server-side session data changed (a run
 * finished, the session was submitted), so the caller can refetch it.
 */
export function useTwinSession(sessionId: string, onSessionChanged: () => void) {
  // One feed per mounted workspace (the workspace is keyed by session id).
  const [feed] = useState(() => new LiveFeed())
  const socketRef = useRef<TwinSocket | null>(null)
  const changedRef = useRef(onSessionChanged)
  changedRef.current = onSessionChanged

  useEffect(() => {
    resetLiveStore()
    const set = useLiveStore.setState

    function handle(message: ServerMessage) {
      switch (message.type) {
        case 'hello': {
          feed.setSignals(message.signals.map((s) => s.name))
          feed.clear(message.run?.t ?? 0)
          if (message.run?.frame) feed.push(message.run.frame, performance.now())
          feed.playback.running = message.run?.status === 'running'
          set({
            hello: message,
            run: message.run
              ? { id: message.run.run_id, status: message.run.status, params: message.run.params }
              : null,
          })
          break
        }
        case 'run.started':
          feed.clear(0)
          feed.playback.running = true
          set({ run: { id: message.run_id, status: 'running', params: message.params }, summary: null })
          break
        case 'frames': {
          const now = performance.now()
          for (const frame of message.frames) feed.push(frame, now)
          break
        }
        case 'run.params':
          set((s) => (s.run?.id === message.run_id ? { run: { ...s.run, params: message.params } } : {}))
          break
        case 'run.status':
          feed.playback.running = message.status === 'running'
          set((s) => (s.run?.id === message.run_id ? { run: { ...s.run, status: message.status } } : {}))
          break
        case 'run.summary':
          feed.playback.running = false
          set((s) => ({ summary: message, run: s.run?.id === message.run_id ? null : s.run }))
          changedRef.current()
          break
        case 'session.closed':
          feed.playback.running = false
          set((s) => ({ run: null, hello: s.hello ? { ...s.hello, can_control: false } : s.hello }))
          changedRef.current()
          break
        case 'error':
          set({ notice: { code: message.code, message: message.message } })
          break
        default:
          break
      }
    }

    const socket = new TwinSocket({
      url: sessionSocketUrl(sessionId),
      getToken: () => useAuthStore.getState().token,
      renewToken: refreshSession,
      onMessage: handle,
      onState: (connection, code) => set({ connection, closeCode: code ?? null }),
    })
    socketRef.current = socket
    socket.connect()
    return () => {
      socket.close()
      socketRef.current = null
    }
  }, [sessionId, feed])

  const send = useCallback((message: ClientMessage): Promise<void> => {
    const socket = socketRef.current
    return socket ? socket.send(message) : Promise.reject(new ControlError('not_connected', 'Not connected'))
  }, [])

  return { feed, send }
}
