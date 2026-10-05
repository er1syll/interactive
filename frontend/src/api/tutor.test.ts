import { describe, expect, it } from 'vitest'

import { SSEParser } from './tutor.ts'

describe('SSEParser', () => {
  it('parses events, even when a chunk ends mid-event', () => {
    const parser = new SSEParser()
    expect(parser.push('event: token\ndata: {"text": "При')).toEqual([])
    expect(parser.push('вет"}\n\nevent: done\r\ndata: {"message_id": 7}\r\n\r\n')).toEqual([
      { event: 'token', data: { text: 'Привет' } },
      { event: 'done', data: { message_id: 7 } },
    ])
  })

  it('skips malformed events and keeps going', () => {
    const parser = new SSEParser()
    expect(parser.push('event: token\ndata: {broken\n\nevent: token\ndata: {"text": "ok"}\n\n')).toEqual([
      { event: 'token', data: { text: 'ok' } },
    ])
  })
})
