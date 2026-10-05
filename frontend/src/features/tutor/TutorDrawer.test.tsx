import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Conversation, SessionOut } from '../../api/types.ts'
import { useAuthStore } from '../../stores/authStore.ts'
import { jsonResponse, PENDULUM, STUDENT } from '../../test/fixtures.ts'
import { TutorDrawer } from './TutorDrawer.tsx'

const SESSION = {
  id: 'session-1',
  runs: [],
  tutor_mode: 'hints',
  variant: { params: { L: 1.1, b: 0 }, locked: ['L', 'g'] },
  twin: PENDULUM,
} as unknown as SessionOut

const CHAT: Conversation = {
  id: 'chat-1',
  session_id: 'session-1',
  tutor_mode: 'hints',
  provider: 'fake',
  guard_active: true,
  materials: 0,
  messages: [],
}

function sseResponse(chunks: string[]): Response {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

const PROPOSAL = { changes: { b: 0.05 }, reason: 'Watch the amplitude.', live: ['b'], needs_reset: [] }

function renderDrawer(onApply = vi.fn()) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <TutorDrawer session={SESSION} run={null} params={{ L: 1.1, b: 0.02 }} canApply onApply={onApply} />
    </QueryClientProvider>,
  )
  return onApply
}

describe('TutorDrawer', () => {
  beforeEach(() => {
    localStorage.clear()
    useAuthStore.setState({ status: 'authenticated', token: 'tok', user: STUDENT })
  })

  it('streams an answer and applies a proposed experiment', async () => {
    const fetchFn = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/tutor/conversations') return Promise.resolve(jsonResponse(CHAT, 201))
      if (url.endsWith('/messages')) {
        expect(JSON.parse(init!.body as string)).toEqual({ content: 'Why?' })
        return Promise.resolve(
          sseResponse([
            'event: meta\ndata: {"user_message_id": 1, "snapshot": {}}\n\nevent: token\ndata: {"text": "Look at "}\n\n',
            'event: token\ndata: {"text": "the chart."}\n\nevent: tool\ndata: ',
            `{"name": "propose_parameters", "input": ${JSON.stringify(PROPOSAL)}}\n\n`,
            'event: done\ndata: {"message_id": 2, "stop": "end", "flagged": false, "usage": {}}\n\n',
          ]),
        )
      }
      return Promise.resolve(jsonResponse({ messages: [] }))
    })
    vi.stubGlobal('fetch', fetchFn)
    const onApply = renderDrawer()

    fireEvent.click(screen.getByRole('button', { name: /AI tutor/ }))
    expect(await screen.findByText('demo mode')).toBeInTheDocument()
    expect(screen.getByText(/not the answers to the tasks/)).toBeInTheDocument()

    fireEvent.change(screen.getByRole('textbox', { name: 'Ask about the lab…' }), { target: { value: 'Why?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    expect(await screen.findByText('Look at the chart.')).toBeInTheDocument()
    expect(screen.getByText('b: 0.02 → 0.05')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Apply' })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(onApply).toHaveBeenCalledWith(PROPOSAL)
    expect(screen.getByText(/Applied/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Helpful answer' })).toBeInTheDocument()
  })

  it('lists the cited course materials as links to the viewer', async () => {
    const citation = { n: 1, document_id: 'd1', title: 'Lecture 3', page: 12, heading: 'Pendulum' }
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url === '/api/tutor/conversations'
            ? jsonResponse({ ...CHAT, materials: 2 }, 201)
            : sseResponse([
                'event: token\ndata: {"text": "It does not depend on mass [1]."}\n\n',
                `event: citation\ndata: ${JSON.stringify(citation)}\n\n`,
                'event: done\ndata: {"message_id": 3, "stop": "end", "flagged": false, "usage": {}}\n\n',
              ]),
        ),
      ),
    )
    renderDrawer()
    fireEvent.click(screen.getByRole('button', { name: /AI tutor/ }))
    expect(await screen.findByText(/course materials: 2/)).toBeInTheDocument()
    fireEvent.change(screen.getByRole('textbox', { name: 'Ask about the lab…' }), { target: { value: 'Mass?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))

    const source = await screen.findByRole('link', { name: '[1] Lecture 3, p. 12 — Pendulum' })
    expect(source).toHaveAttribute('href', '/documents/d1?title=Lecture+3&page=12')
    expect(source).toHaveAttribute('target', '_blank')
  })

  it('explains the hourly limit', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          url === '/api/tutor/conversations'
            ? jsonResponse(CHAT, 201)
            : jsonResponse({ detail: 'Too many questions to the tutor. Try again later.' }, 429, { 'Retry-After': '90' }),
        ),
      ),
    )
    renderDrawer()
    fireEvent.click(screen.getByRole('button', { name: /AI tutor/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Suggest an experiment with damping' }))

    expect(await screen.findByText('Too many questions. Try again in 2 min.')).toBeInTheDocument()
  })

  it('remembers that it was open', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(jsonResponse(CHAT, 201))))
    renderDrawer()
    fireEvent.click(screen.getByRole('button', { name: /AI tutor/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Close the tutor' }))
    expect(localStorage.getItem('twinlab.tutor.open')).toBe('0')
    fireEvent.click(screen.getByRole('button', { name: /AI tutor/ }))
    expect(localStorage.getItem('twinlab.tutor.open')).toBe('1')
  })
})
