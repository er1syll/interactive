import { openStream } from './client.ts'
import type { Citation, Proposal } from './types.ts'

/** Events of POST /api/tutor/conversations/{id}/messages (docs/08_backend_api.md §4). */
export type TutorEvent =
  | { event: 'meta'; data: { user_message_id: number; snapshot: TwinSnapshot } }
  | { event: 'token'; data: { text: string } }
  | { event: 'tool'; data: { name: 'propose_parameters'; input: Proposal } }
  | { event: 'citation'; data: Citation }
  | { event: 'error'; data: { code: 'llm_unavailable' | 'refused' | string; message: string } }
  | {
      event: 'done'
      data: { message_id: number; stop: string; flagged: boolean; usage: Record<string, number> }
    }

export interface TwinSnapshot {
  current_run: { status: 'running' | 'paused'; t_s: number; params: Record<string, number> } | null
  finished_runs: number
  last_finished_run: { metrics: Record<string, number | null> } | null
}

/** Splits a text/event-stream into events; feed it chunks as they arrive. */
export class SSEParser {
  private buffer = ''

  push(chunk: string): TutorEvent[] {
    this.buffer += chunk.replace(/\r\n/g, '\n')
    const events: TutorEvent[] = []
    let end: number
    while ((end = this.buffer.indexOf('\n\n')) >= 0) {
      const block = this.buffer.slice(0, end)
      this.buffer = this.buffer.slice(end + 2)
      let event = 'message'
      const data: string[] = []
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
      }
      if (data.length) {
        try {
          events.push({ event, data: JSON.parse(data.join('\n')) } as TutorEvent)
        } catch {
          // A malformed event is skipped; the stream goes on.
        }
      }
    }
    return events
  }
}

/** Ask the tutor; ``onEvent`` gets every event as it arrives. Throws ApiError (429, 403…). */
export async function askTutor(
  conversationId: string,
  content: string,
  onEvent: (event: TutorEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await openStream(`/api/tutor/conversations/${conversationId}/messages`, {
    method: 'POST',
    body: { content },
    signal,
  })
  if (!response.body) return
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  const parser = new SSEParser()
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    for (const event of parser.push(value)) onEvent(event)
  }
}
