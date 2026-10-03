import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { SessionOut } from '../../api/types.ts'
import { useAuthStore } from '../../stores/authStore.ts'
import { jsonResponse, PENDULUM, STUDENT } from '../../test/fixtures.ts'
import { parseNumber, TaskPanel } from './TaskPanel.tsx'

const SESSION = {
  id: 'session-1',
  draft_answers: { t1: 2.2 },
  lab: {
    tasks: [
      { id: 't1', order_index: 1, type: 'numeric', prompt_md: 'Period T, s', choices: null, points: 3 },
      {
        id: 't4',
        order_index: 4,
        type: 'choice',
        prompt_md: 'Mass doubled?',
        choices: ['Increases', 'Decreases', 'No change'],
        points: 2,
      },
    ],
  },
  twin: PENDULUM,
} as unknown as SessionOut

describe('parseNumber', () => {
  it.each([
    ['2,01', 2.01],
    [' 2.01 ', 2.01],
    ['-3', -3],
    ['', null],
    ['abc', 'invalid'],
    ['1,2,3', 'invalid'],
  ])('%s → %s', (text, expected) => {
    expect(parseNumber(text)).toBe(expected)
  })
})

describe('TaskPanel', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    useAuthStore.setState({ status: 'authenticated', token: 'tok', user: STUDENT })
  })
  afterEach(() => vi.useRealTimers())

  it('shows the saved draft and saves changes after a pause in typing', async () => {
    const fetchFn = vi.fn(() => Promise.resolve(jsonResponse({ draft_answers: {}, saved_at: '' })))
    vi.stubGlobal('fetch', fetchFn)
    render(<TaskPanel session={SESSION} canEdit />)

    const box = screen.getByRole('textbox', { name: 'Answer' })
    expect(box).toHaveValue('2.2')
    fireEvent.change(box, { target: { value: '2,01' } })
    fireEvent.click(screen.getByRole('radio', { name: 'No change' }))
    expect(fetchFn).not.toHaveBeenCalled() // waits for the pause

    await act(async () => {
      await vi.advanceTimersByTimeAsync(800)
    })
    expect(fetchFn).toHaveBeenCalledOnce()
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/sessions/session-1/draft')
    expect(init.method).toBe('PUT')
    expect(JSON.parse(init.body as string)).toEqual({ answers: { t1: 2.01, t4: 2 } })
    expect(screen.getByText('Saved')).toBeInTheDocument()
  })

  it('flags an invalid number and leaves it out of the save', async () => {
    const fetchFn = vi.fn(() => Promise.resolve(jsonResponse({})))
    vi.stubGlobal('fetch', fetchFn)
    render(<TaskPanel session={SESSION} canEdit />)

    fireEvent.change(screen.getByRole('textbox', { name: 'Answer' }), { target: { value: 'two' } })
    expect(screen.getByText(/Enter a number/)).toBeInTheDocument()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(800)
    })
    const [, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit]
    expect(JSON.parse(init.body as string)).toEqual({ answers: { t4: null } })
  })

  it('is read-only when the student cannot edit', () => {
    render(<TaskPanel session={SESSION} canEdit={false} />)
    expect(screen.getByRole('textbox', { name: 'Answer' })).toBeDisabled()
    expect(screen.getByRole('radio', { name: 'No change' })).toBeDisabled()
  })
})
