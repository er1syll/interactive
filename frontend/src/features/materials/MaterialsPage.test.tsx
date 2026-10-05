import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Course, MaterialDocument } from '../../api/types.ts'
import { useAuthStore } from '../../stores/authStore.ts'
import { jsonResponse, STUDENT } from '../../test/fixtures.ts'
import { MaterialsPage } from './MaterialsPage.tsx'

const COURSE: Course = { id: 'c1', code: 'PHY101', title: 'Physics I', role: 'teacher', documents: 0 }

function doc(status: MaterialDocument['status'], extra: Partial<MaterialDocument> = {}): MaterialDocument {
  return {
    id: 'd1',
    course_id: 'c1',
    title: 'Lecture 3',
    filename: 'lecture3.pdf',
    mime: 'application/pdf',
    size_bytes: 2_400_000,
    language: 'ru',
    status,
    pages: status === 'ready' ? 12 : null,
    chunks: status === 'ready' ? 30 : null,
    error: null,
    created_at: '2026-10-05T10:00:00Z',
    needs_reindex: false,
    ...extra,
  }
}

function renderPage() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MaterialsPage />
    </QueryClientProvider>,
  )
}

describe('MaterialsPage', () => {
  beforeEach(() => {
    useAuthStore.setState({ status: 'authenticated', token: 'tok', user: { ...STUDENT, role: 'teacher' } })
  })

  it('uploads a file and follows its processing until it is ready', async () => {
    let documents: MaterialDocument[] = []
    let listed = 0
    const fetchFn = vi.fn((url: string, init?: RequestInit) => {
      if (url === '/api/courses') return Promise.resolve(jsonResponse([COURSE]))
      if (url === '/api/courses/c1/documents' && init?.method === 'POST') {
        const form = init.body as FormData
        expect((form.get('file') as File).name).toBe('lecture3.pdf')
        expect(form.get('title')).toBe('Lecture 3')
        expect((init.headers as Record<string, string>)['Content-Type']).toBeUndefined()
        documents = [doc('processing')]
        return Promise.resolve(jsonResponse(documents[0], 202))
      }
      if (url === '/api/courses/c1/documents') {
        listed += 1
        if (documents.length && listed > 3) documents = [doc('ready')]
        return Promise.resolve(jsonResponse(documents))
      }
      return Promise.resolve(jsonResponse({}))
    })
    vi.stubGlobal('fetch', fetchFn)
    renderPage()

    expect(await screen.findByText(/No materials yet/)).toBeInTheDocument()
    const file = new File(['%PDF-1.4'], 'lecture3.pdf', { type: 'application/pdf' })
    fireEvent.change(screen.getByLabelText('File'), { target: { files: [file] } })
    fireEvent.change(screen.getByLabelText('Title (optional)'), { target: { value: 'Lecture 3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Upload' }))

    expect(await screen.findByText('processing')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('ready')).toBeInTheDocument(), { timeout: 6000 })
    const row = screen.getByRole('row', { name: /Lecture 3/ })
    expect(within(row).getByText('12 pages · 30 chunks')).toBeInTheDocument()
    expect(within(row).getByText('2.3 MB')).toBeInTheDocument()
  }, 10_000)

  it('explains failures and offers a reindex, and asks before deleting', async () => {
    const calls: string[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        calls.push(`${init?.method ?? 'GET'} ${url}`)
        if (url === '/api/courses') return Promise.resolve(jsonResponse([COURSE]))
        if (url === '/api/courses/c1/documents')
          return Promise.resolve(jsonResponse([doc('failed', { error: 'no text found (a scanned PDF needs OCR first)' })]))
        return Promise.resolve(new Response(null, { status: 204 }))
      }),
    )
    renderPage()

    expect(await screen.findByText(/needs OCR first/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reindex' }))
    await waitFor(() => expect(calls).toContain('POST /api/documents/d1/reprocess'))

    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(calls).not.toContain('DELETE /api/documents/d1')
    fireEvent.click(screen.getByRole('button', { name: 'Really delete?' }))
    await waitFor(() => expect(calls).toContain('DELETE /api/documents/d1'))
  })

  it('shows a readable upload error', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        if (url === '/api/courses') return Promise.resolve(jsonResponse([COURSE]))
        if (init?.method === 'POST') return Promise.resolve(jsonResponse({ detail: 'The file is over 20 MB' }, 413))
        return Promise.resolve(jsonResponse([]))
      }),
    )
    renderPage()
    const file = new File(['x'], 'big.pdf', { type: 'application/pdf' })
    fireEvent.change(await screen.findByLabelText('File'), { target: { files: [file] } })
    fireEvent.click(screen.getByRole('button', { name: 'Upload' }))
    expect(await screen.findByText('The file is too large (20 MB max).')).toBeInTheDocument()
  })
})
