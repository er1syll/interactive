import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, it } from 'vitest'

import type { Me } from '../api/types.ts'
import { type AuthStatus, useAuthStore } from '../stores/authStore.ts'
import { STUDENT } from '../test/fixtures.ts'
import { RequireAuth, RequireRole, RoleHome } from './guards.tsx'

function renderAt(path: string, status: AuthStatus, user: Me | null = null) {
  useAuthStore.setState({ status, user, token: user ? 'token' : null })
  const router = createMemoryRouter(
    [
      { path: '/login', element: <p>login page</p> },
      {
        element: <RequireAuth />,
        children: [
          { path: '/', element: <RoleHome /> },
          {
            element: <RequireRole roles={['student']} />,
            children: [{ path: '/dashboard', element: <p>student dashboard</p> }],
          },
          { path: '/t/assignments', element: <p>teacher assignments</p> },
        ],
      },
    ],
    { initialEntries: [path] },
  )
  render(<RouterProvider router={router} />)
  return router
}

describe('route guards', () => {
  it('waits while the session is being restored', () => {
    renderAt('/dashboard', 'unknown')
    expect(screen.getByRole('status')).toBeInTheDocument()
  })

  it('sends anonymous visitors to login and remembers where they were going', () => {
    const router = renderAt('/dashboard', 'anonymous')
    expect(screen.getByText('login page')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?next=%2Fdashboard')
  })

  it('lets a student into student pages', () => {
    renderAt('/dashboard', 'authenticated', STUDENT)
    expect(screen.getByText('student dashboard')).toBeInTheDocument()
  })

  it('sends a teacher away from student pages to their own home', () => {
    renderAt('/dashboard', 'authenticated', { ...STUDENT, role: 'teacher' })
    expect(screen.getByText('teacher assignments')).toBeInTheDocument()
  })

  it('the root path opens the right home page for the role', () => {
    renderAt('/', 'authenticated', STUDENT)
    expect(screen.getByText('student dashboard')).toBeInTheDocument()
  })
})
