import { z } from 'zod'

import { endSession, startSession, useSession } from './session'

export class ApiError extends Error {
  /** HTTP status; 0 when the API could not be reached at all. */
  readonly status: number
  /** The telemetry backend that failed (e.g. "Loki"), when the API itself works. */
  readonly backend: string | null

  constructor(status: number, message: string, backend: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.backend = backend
  }
}

type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE'
type Params = Record<string, string | number | boolean | null | undefined>

interface Options {
  params?: Params
  body?: unknown
  signal?: AbortSignal
}

const errorBody = z.object({
  detail: z.union([z.string(), z.array(z.object({ msg: z.string() }))]),
  backend: z.string().optional(),
})

async function toError(response: Response): Promise<ApiError> {
  const parsed = errorBody.safeParse(await response.json().catch(() => null))
  if (!parsed.success) {
    // Not an answer of our API: a proxy in front of it could not reach it.
    return new ApiError(response.status, `The Sentinel API is not reachable (${response.status})`)
  }
  const { detail, backend } = parsed.data
  const message = typeof detail === 'string' ? detail : detail.map((d) => d.msg).join('; ')
  return new ApiError(response.status, message, backend ?? null)
}

async function send(method: Method, path: string, options: Options): Promise<Response> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(options.params ?? {})) {
    if (value !== null && value !== undefined && value !== '') query.set(key, String(value))
  }
  const headers = new Headers()
  const { token } = useSession.getState()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (options.body !== undefined) headers.set('Content-Type', 'application/json')
  try {
    return await fetch(`/api${path}${query.size ? `?${query.toString()}` : ''}`, {
      method,
      headers,
      body: options.body === undefined ? null : JSON.stringify(options.body),
      signal: options.signal ?? null,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'The Sentinel API is not reachable')
  }
}

let refreshing: Promise<boolean> | null = null

/** Renews the session with the refresh cookie. Concurrent callers share one request. */
export function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    const response = await send('POST', '/auth/refresh', {})
    if (response.ok) {
      startSession(await response.json())
      return true
    }
    if (response.status !== 401) throw await toError(response)
    endSession()
    return false
  })().finally(() => {
    refreshing = null
  })
  return refreshing
}

async function request(method: Method, path: string, options: Options = {}): Promise<Response> {
  let response = await send(method, path, options)
  if (response.status === 401 && (await refreshSession())) {
    response = await send(method, path, options)
  }
  if (!response.ok) throw await toError(response)
  return response
}

export async function get<T>(path: string, schema: z.ZodType<T>, options?: Options): Promise<T> {
  return schema.parse(await (await request('GET', path, options)).json())
}

export async function mutate<T>(
  method: Exclude<Method, 'GET'>,
  path: string,
  schema: z.ZodType<T>,
  body?: unknown,
): Promise<T> {
  const response = await request(method, path, { body })
  return schema.parse(response.status === 204 ? undefined : await response.json())
}

/** Login does not go through `request`: its 401 means wrong credentials, not an expired session. */
export async function login(email: string, password: string): Promise<void> {
  const response = await send('POST', '/auth/login', { body: { email, password } })
  if (!response.ok) throw await toError(response)
  startSession(await response.json())
}

export async function logout(): Promise<void> {
  try {
    await send('POST', '/auth/logout', {})
  } finally {
    endSession()
  }
}
