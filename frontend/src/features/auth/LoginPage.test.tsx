import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '../../stores/authStore.ts'
import { jsonResponse, tokenOut } from '../../test/fixtures.ts'
import { LoginPage } from './LoginPage.tsx'

function renderLogin(path = '/login') {
  useAuthStore.setState({ status: 'anonymous', token: null, user: null })
  const router = createMemoryRouter(
    [
      { path: '/login', element: <LoginPage /> },
      { path: '/labs/:id', element: <p>lab page</p> },
      { path: '/dashboard', element: <p>dashboard</p> },
    ],
    { initialEntries: [path] },
  )
  render(<RouterProvider router={router} />)
  return router
}

async function fillAndSubmit(email: string, password: string) {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Email'), email)
  await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}

describe('LoginPage', () => {
  it('shows an error for wrong credentials', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(jsonResponse({ detail: 'Wrong email or password' }, 401))),
    )
    renderLogin()
    await fillAndSubmit('student1@example.com', 'wrong')
    expect(await screen.findByRole('alert')).toHaveTextContent('Wrong email or password')
    expect(useAuthStore.getState().status).toBe('anonymous')
  })

  it('tells the user to wait when rate limited', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(jsonResponse({ detail: 'Too many' }, 429, { 'Retry-After': '30' }))),
    )
    renderLogin()
    await fillAndSubmit('student1@example.com', 'wrong')
    expect(await screen.findByRole('alert')).toHaveTextContent('Wait 30 s')
  })

  it('signs in and goes back to the page the user wanted', async () => {
    const fetchFn = vi.fn(() => Promise.resolve(jsonResponse(tokenOut('abc'))))
    vi.stubGlobal('fetch', fetchFn)
    const router = renderLogin('/login?next=%2Flabs%2F42')

    await fillAndSubmit('student1@example.com', 'secret-pass')

    expect(await screen.findByText('lab page')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/labs/42')
    expect(useAuthStore.getState().token).toBe('abc')
    const [url, init] = fetchFn.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('/api/auth/login')
    expect(JSON.parse(init.body as string)).toEqual({
      email: 'student1@example.com',
      password: 'secret-pass',
    })
  })

  it('ignores an unsafe next link', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(jsonResponse(tokenOut('abc')))))
    renderLogin('/login?next=https%3A%2F%2Fevil.example')
    await fillAndSubmit('student1@example.com', 'secret-pass')
    expect(await screen.findByText('dashboard')).toBeInTheDocument()
  })
})
