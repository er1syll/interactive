import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Me, SubmissionOut } from '../../api/types.ts'
import { useAuthStore } from '../../stores/authStore.ts'
import { jsonResponse, PENDULUM, STUDENT } from '../../test/fixtures.ts'
import { ResultsPage } from './ResultsPage.tsx'

const TEACHER: Me = { ...STUDENT, id: '99999999-9999-9999-9999-999999999999', role: 'teacher', groups: [] }

function task(id: string, order: number, type: 'numeric' | 'choice', points: number) {
  return {
    id,
    order_index: order,
    type,
    prompt_md: `Task ${order}`,
    choices: type === 'choice' ? ['Increases', 'Decreases', 'No change'] : null,
    points,
  }
}

function submission(expectedVisible: boolean): SubmissionOut {
  return {
    id: 'sub-1',
    session_id: 'session-1',
    assignment_id: 'a-1',
    lab_title: 'Lab 1. Period of a pendulum',
    student: { id: STUDENT.id, full_name: STUDENT.full_name, email: STUDENT.email },
    attempt_no: 1,
    attempts_used: 1,
    max_attempts: 3,
    submitted_at: '2026-10-01T10:00:00Z',
    due_at: '2026-10-30T10:00:00Z',
    is_late: false,
    status: 'auto_graded',
    session_status: 'graded',
    auto_score: 3,
    final_score: 3,
    max_score: 5,
    conclusion_md: null,
    teacher_comment: null,
    expected_visible: expectedVisible,
    variant_params: { L: 1.1, theta0: 8 },
    twin: PENDULUM,
    tutor_conversation_id: null,
    answers: [
      {
        task: task('t1', 1, 'numeric', 3),
        answer: 2.106,
        is_correct: true,
        score: 3,
        expected: expectedVisible ? { value: 2.1059, tolerance: 0.042, tolerance_pct: 2, choice: null } : null,
        feedback: null,
      },
      {
        task: task('t4', 2, 'choice', 2),
        answer: null,
        is_correct: false,
        score: 0,
        expected: expectedVisible ? { value: null, tolerance: null, tolerance_pct: null, choice: 2 } : null,
        feedback: null,
      },
    ],
  }
}

function renderPage(user: Me, data: SubmissionOut) {
  useAuthStore.setState({ status: 'authenticated', token: 'tok', user })
  vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(jsonResponse(data))))
  const router = createMemoryRouter([{ path: '/submissions/:submissionId', element: <ResultsPage /> }], {
    initialEntries: ['/submissions/sub-1'],
  })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

describe('ResultsPage', () => {
  beforeEach(() => vi.unstubAllGlobals())

  it('shows the student their score and verdicts, hiding answers before the due date', async () => {
    renderPage(STUDENT, submission(false))

    expect(await screen.findByTestId('score')).toHaveTextContent('3 / 5')
    const [first, second] = screen.getAllByRole('listitem')
    expect(within(first!).getByText('2.106')).toBeInTheDocument()
    expect(within(first!).getByText(/correct/)).toBeInTheDocument()
    expect(within(second!).getByText('no answer')).toBeInTheDocument()
    expect(within(second!).getByText(/incorrect/)).toBeInTheDocument()
    expect(screen.queryByText('Correct answer')).not.toBeInTheDocument()
    expect(screen.getByText(/Correct answers are shown after the due date/)).toBeInTheDocument()
    expect(screen.getByText('Attempts left: 2')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'New attempt' })).toBeEnabled()
    expect(screen.getByRole('link', { name: /Back to the lab/ })).toHaveAttribute('href', '/labs/a-1')
  })

  it('shows the teacher the student and the expected values', async () => {
    renderPage(TEACHER, submission(true))

    expect(await screen.findByText(`${STUDENT.full_name} ·`)).toBeInTheDocument()
    const [first, second] = screen.getAllByRole('listitem')
    expect(within(first!).getByText("Student's answer")).toBeInTheDocument()
    expect(within(first!).getByText('2.1059 (tolerance ±2%)')).toBeInTheDocument()
    expect(within(second!).getByText('No change')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New attempt' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Back to the group/ })).toHaveAttribute('href', '/t/assignments/a-1')
  })
})
