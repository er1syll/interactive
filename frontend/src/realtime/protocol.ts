/** Messages of /ws/sessions/{id} (docs/08_backend_api.md §3). */

export type Params = Record<string, number>

export interface SignalSpec {
  name: string
  unit: string
  label: string
}

export interface RunInfo {
  run_id: string
  status: 'running' | 'paused'
  t: number
  params: Params
  /** Latest frame, so a tab that (re)connects to a paused run can draw it. */
  frame: FrameData | null
}

export interface HelloMessage {
  type: 'hello'
  session_id: string
  role: 'student' | 'observer'
  can_control: boolean
  frame_rate: number
  signals: SignalSpec[]
  params: Params
  locked: string[]
  live: string[]
  run: RunInfo | null
}

export interface FrameData {
  t: number
  v: Record<string, number>
}

export interface RunStartedMessage {
  type: 'run.started'
  run_id: string
  params: Params
  t: number
}

export interface FramesMessage {
  type: 'frames'
  run_id: string
  seq: number
  frames: FrameData[]
}

export interface RunParamsMessage {
  type: 'run.params'
  run_id: string
  params: Params
  changed: Params
  t: number
}

export interface RunStatusMessage {
  type: 'run.status'
  run_id: string
  status: 'paused' | 'running'
  t: number
}

export interface RunSummaryMessage {
  type: 'run.summary'
  run_id: string
  status: 'stopped' | 'failed'
  t: number
  metrics: Record<string, number | null>
  error: string | null
}

/** The session was submitted (in this or another tab): everything is read-only now. */
export interface SessionClosedMessage {
  type: 'session.closed'
  status: 'submitted' | 'graded'
}

export interface AckMessage {
  type: 'ack'
  req: string | null
}

export interface ErrorMessage {
  type: 'error'
  req: string | null
  code: string
  message: string
}

export interface PongMessage {
  type: 'pong'
  req: string | null
}

export type ServerMessage =
  | HelloMessage
  | RunStartedMessage
  | FramesMessage
  | RunParamsMessage
  | RunStatusMessage
  | RunSummaryMessage
  | SessionClosedMessage
  | AckMessage
  | ErrorMessage
  | PongMessage

/** ``via: 'tutor'``: the student applied a value the AI tutor proposed (logged as such). */
export type ClientMessage =
  | { type: 'run.start' | 'run.reset'; params?: Params; via?: 'tutor' }
  | { type: 'control.set'; params: Params; via?: 'tutor' }
  | { type: 'run.pause' | 'run.resume' | 'run.stop' | 'ping' }
