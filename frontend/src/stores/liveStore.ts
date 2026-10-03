import { create } from 'zustand'

import type { HelloMessage, Params, RunSummaryMessage } from '../realtime/protocol.ts'
import type { ConnectionState } from '../realtime/socket.ts'

export interface LiveRun {
  id: string
  status: 'running' | 'paused'
  params: Params
}

/** Low-frequency live state (connection, current run). Frames are not here: see LiveFeed. */
interface LiveState {
  connection: ConnectionState
  closeCode: number | null
  hello: HelloMessage | null
  run: LiveRun | null
  summary: RunSummaryMessage | null
  notice: { code: string; message: string } | null
}

const INITIAL: LiveState = {
  connection: 'connecting',
  closeCode: null,
  hello: null,
  run: null,
  summary: null,
  notice: null,
}

export const useLiveStore = create<LiveState>()(() => INITIAL)

export function resetLiveStore(): void {
  useLiveStore.setState(INITIAL, true)
}
