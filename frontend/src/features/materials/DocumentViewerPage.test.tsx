import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '../../stores/authStore.ts'
import { STUDENT } from '../../test/fixtures.ts'
import { DocumentViewerPage } from './DocumentViewerPage.tsx'

function renderAt(path: string, body: string, type: string) {
  vi.stubGlobal(
    'fetch',
    vi.fn(() =>
      Promise.resolve(
        new Response(body, {
          headers: { 'Content-Type': type, 'Content-Disposition': `inline; filename="notes.md"` },
        }),
      ),
    ),
  )
  const router = createMemoryRouter([{ path: '/documents/:documentId', element: <DocumentViewerPage /> }], {
    initialEntries: [path],
  })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
}

describe('DocumentViewerPage', () => {
  beforeEach(() => {
    useAuthStore.setState({ status: 'authenticated', token: 'tok', user: STUDENT })
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:doc'), revokeObjectURL: vi.fn() })
  })

  it('renders a Markdown material', async () => {
    renderAt('/documents/d1?title=Lecture+3', '# Pendulum\n\nThe period does not depend on mass.', 'text/markdown')
    expect(await screen.findByRole('heading', { name: 'Pendulum' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Lecture 3' })).toBeInTheDocument()
  })

  it('opens a PDF at the cited page', async () => {
    renderAt('/documents/d1?title=Lecture+3&page=12', '%PDF-1.4', 'application/pdf')
    expect(await screen.findByTitle('Lecture 3')).toHaveAttribute('src', 'blob:doc#page=12')
    expect(screen.getByText('p. 12')).toBeInTheDocument()
  })
})
