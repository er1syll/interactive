import { act, fireEvent, render, screen, within } from '@testing-library/react'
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
    render(<TaskPanel session={SESSION} canEdit={false} onSubmitted={vi.fn()} />)
    expect(screen.getByRole('textbox', { name: 'Answer' })).toBeDisabled()
    expect(screen.getByRole('radio', { name: 'No change' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Submit' })).not.toBeInTheDocument()
  })

  it('submits the current answers after a confirmation', async () => {
    const submission = { id: 'sub-1' }
    const fetchFn = vi.fn(() => Promise.resolve(jsonResponse(submission, 201)))
    vi.stubGlobal('fetch', fetchFn)
    const onSubmitted = vi.fn()
    render(<TaskPanel session={SESSION} canEdit onSubmitted={onSubmitted} />)

    fireEvent.change(screen.getByRole('textbox', { name: 'Answer' }), { target: { value: '2,05' } })
    fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
    expect(screen.getByText('Tasks without an answer: 1')).toBeInTheDocument() // the choice
    expect(fetchFn).not.toHaveBeenCalled()

    fireEvent.click(within(screen.getByRole('group', { name: 'Submit your work?' })).getByRole('button', { name: 'Submit' }))
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })

    expect(fetchFn).toHaveBeenCalledOnce() // the pending draft save was cancelled
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/sessions/session-1/submission')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual({ answers: { t1: 2.05, t4: null } })
    expect(onSubmitted).toHaveBeenCalledWith(submission)
  })

  it('does not submit while an answer is not a number', () => {
    vi.stubGlobal('fetch', vi.fn())
    render(<TaskPanel session={SESSION} canEdit onSubmitted={vi.fn()} />)
    fireEvent.change(screen.getByRole('textbox', { name: 'Answer' }), { target: { value: 'two' } })
    fireEvent.click(screen.getByRole('button', { name: 'Submit' }))

    const dialog = screen.getByRole('group', { name: 'Submit your work?' })
    expect(within(dialog).getByText('Fix the answers marked in red first.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Submit' })).toBeDisabled()
  })

  it('shows why a submission failed', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(jsonResponse({ detail: 'This session is no longer active' }, 409))),
    )
    const onSubmitted = vi.fn()
    render(<TaskPanel session={SESSION} canEdit onSubmitted={onSubmitted} />)
    fireEvent.click(screen.getByRole('button', { name: 'Submit' }))
    fireEvent.click(within(screen.getByRole('group', { name: 'Submit your work?' })).getByRole('button', { name: 'Submit' }))
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })

    expect(screen.getByRole('alert')).toHaveTextContent('This attempt has already been submitted.')
    expect(onSubmitted).not.toHaveBeenCalled()
  })
})
