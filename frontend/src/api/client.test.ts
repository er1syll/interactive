import { beforeEach, describe, expect, it, vi } from 'vitest'

import { useAuthStore } from '../stores/authStore.ts'
import { jsonResponse, STUDENT, tokenOut } from '../test/fixtures.ts'
import { api, ApiError } from './client.ts'

type Handler = (url: string, init: RequestInit) => Response

function mockFetch(handler: Handler) {
  const fn = vi.fn((url: string, init: RequestInit = {}) => Promise.resolve(handler(url, init)))
  vi.stubGlobal('fetch', fn)
  return fn
}

function authHeader(init: RequestInit): string | undefined {
  return (init.headers as Record<string, string> | undefined)?.Authorization
}

const refreshCalls = (fn: ReturnType<typeof mockFetch>) =>
  fn.mock.calls.filter(([url]) => url === '/api/auth/refresh').length

describe('api client', () => {
  beforeEach(() => {
    useAuthStore.setState({ status: 'authenticated', token: 'old', user: STUDENT })
  })

  it('sends the access token and JSON body', async () => {
    const fetchFn = mockFetch(() => jsonResponse({ ok: true }))
    await api('/api/x', { method: 'POST', body: { a: 1 } })
    const [, init = {}] = fetchFn.mock.calls[0]!
    expect(authHeader(init)).toBe('Bearer old')
    expect(init.body).toBe('{"a":1}')
  })

  it('renews an expired token once and retries the request', async () => {
    const fetchFn = mockFetch((url, init) => {
      if (url === '/api/auth/refresh') return jsonResponse(tokenOut('new'))
      return authHeader(init) === 'Bearer old'
        ? jsonResponse({ detail: 'expired' }, 401)
        : jsonResponse({ ok: true })
    })

    await expect(api('/api/x')).resolves.toEqual({ ok: true })
    expect(useAuthStore.getState().token).toBe('new')
    expect(refreshCalls(fetchFn)).toBe(1)
  })

  it('lets parallel requests share one refresh', async () => {
    const fetchFn = mockFetch((url, init) => {
      if (url === '/api/auth/refresh') return jsonResponse(tokenOut('new'))
      return authHeader(init) === 'Bearer old' ? jsonResponse({}, 401) : jsonResponse({ ok: url })
    })

    const results = await Promise.all([api('/api/a'), api('/api/b'), api('/api/c')])

    expect(results).toEqual([{ ok: '/api/a' }, { ok: '/api/b' }, { ok: '/api/c' }])
    expect(refreshCalls(fetchFn)).toBe(1)
  })

  it('signs out when the session cannot be renewed', async () => {
    mockFetch(() => jsonResponse({ detail: 'nope' }, 401))

    const error = await api('/api/x').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(401)
    expect(useAuthStore.getState().status).toBe('anonymous')
  })

  it('does not try to refresh for anonymous requests', async () => {
    useAuthStore.setState({ status: 'anonymous', token: null, user: null })
    const fetchFn = mockFetch(() => jsonResponse({ detail: 'Not authenticated' }, 401))
    await expect(api('/api/x')).rejects.toBeInstanceOf(ApiError)
    expect(refreshCalls(fetchFn)).toBe(0)
  })

  it('handles 204 and reads Retry-After and detail', async () => {
    mockFetch((url) =>
      url === '/api/empty'
        ? new Response(null, { status: 204 })
        : jsonResponse({ detail: 'Too many' }, 429, { 'Retry-After': '42' }),
    )
    await expect(api('/api/empty')).resolves.toBeUndefined()
    const error = (await api('/api/limited').catch((e: unknown) => e)) as ApiError
    expect(error.retryAfter).toBe(42)
    expect(error.detail).toBe('Too many')
  })
})
