import { useAuthStore } from '../stores/authStore.ts'
import type { TokenOut } from './types.ts'

/** Error for a non-2xx API response. ``body`` is the parsed JSON (or null). */
export class ApiError extends Error {
  readonly status: number
  readonly body: unknown
  /** Seconds from a Retry-After header (429), if any. */
  readonly retryAfter: number | null

  constructor(status: number, body: unknown, retryAfter: number | null = null) {
    super(`API request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.body = body
    this.retryAfter = retryAfter
  }

  /** FastAPI's ``detail`` message, when it is a plain string. */
  get detail(): string | null {
    const detail = (this.body as { detail?: unknown } | null)?.detail
    return typeof detail === 'string' ? detail : null
  }
}

let refreshing: Promise<boolean> | null = null

/**
 * Get a new access token with the refresh cookie. Parallel callers share one
 * request. Signs out (and resolves false) if the session can't be renewed.
 */
export function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    const { signIn, signOut } = useAuthStore.getState()
    try {
      const response = await fetch('/api/auth/refresh', {
        method: 'POST',
        headers: { Accept: 'application/json' },
      })
      if (!response.ok) {
        signOut()
        return false
      }
      signIn((await response.json()) as TokenOut)
      return true
    } catch {
      signOut()
      return false
    } finally {
      refreshing = null
    }
  })()
  return refreshing
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  signal?: AbortSignal
  /** Send the access token (and renew it once on 401). Default true. */
  auth?: boolean
}

function parseRetryAfter(value: string | null): number | null {
  if (value === null) return null
  const seconds = Number(value)
  return Number.isFinite(seconds) ? seconds : null
}

/** Send a request with the access token, renewing it once on 401. */
async function request(path: string, options: RequestOptions, accept: string): Promise<Response> {
  const { method = 'GET', body, signal, auth = true } = options
  const isForm = body instanceof FormData

  const send = () => {
    const headers: Record<string, string> = { Accept: accept }
    // A FormData body sets its own multipart Content-Type (with the boundary).
    if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'
    const token = useAuthStore.getState().token
    if (auth && token) headers.Authorization = `Bearer ${token}`
    return fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
      signal,
    })
  }

  let response = await send()
  if (response.status === 401 && auth && useAuthStore.getState().token) {
    // The access token expired: renew it once and try again.
    if (await refreshSession()) response = await send()
  }
  return response
}

async function failure(response: Response): Promise<ApiError> {
  const data: unknown = await response.json().catch(() => null)
  return new ApiError(response.status, data, parseRetryAfter(response.headers.get('Retry-After')))
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await request(path, options, 'application/json')
  if (!response.ok) throw await failure(response)
  return (response.status === 204 ? undefined : await response.json().catch(() => null)) as T
}

/** Open a streamed response (Server-Sent Events); throws ApiError if it isn't 2xx. */
export async function openStream(path: string, options: RequestOptions = {}): Promise<Response> {
  const response = await request(path, options, 'text/event-stream')
  if (!response.ok) throw await failure(response)
  return response
}

export interface FetchedFile {
  blob: Blob
  type: string
  filename: string | null
}

/** Fetch a file the API serves (with the access token), e.g. to show it in the app. */
export async function fetchFile(path: string, signal?: AbortSignal): Promise<FetchedFile> {
  const response = await request(path, { signal }, '*/*')
  if (!response.ok) throw await failure(response)
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const encoded = /filename\*=utf-8''([^;]+)/i.exec(disposition)?.[1]
  const plain = /filename="?([^";]+)"?/i.exec(disposition)?.[1]
  return {
    blob: await response.blob(),
    type: (response.headers.get('Content-Type') ?? '').split(';')[0]!.trim(),
    filename: encoded ? decodeURIComponent(encoded) : (plain ?? null),
  }
}

/** Download a file the API serves (e.g. a run's telemetry CSV). */
export async function downloadFile(path: string, filename: string): Promise<void> {
  const response = await request(path, {}, '*/*')
  if (!response.ok) throw await failure(response)
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
