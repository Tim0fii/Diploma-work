import { vi } from 'vitest'

import type { User } from '../api/schemas'

export const admin: User = {
  id: 'u1',
  email: 'admin@example.com',
  role: 'admin',
  is_active: true,
  created_at: '2027-01-26T10:00:00Z',
  last_login_at: null,
}

export interface Call {
  method: string
  path: string
  params: URLSearchParams
  token: string | null
  body: unknown
}

type Answer = Response | object | undefined
type Handler = (call: Call) => Answer

export const fail = (status: number, detail: string, backend?: string) =>
  Response.json({ detail, backend }, { status })

/** Replaces fetch. Keys look like "GET /services"; a missing route fails the test loudly. */
export function fakeApi(handlers: Record<string, Handler>): Call[] {
  const calls: Call[] = []
  vi.stubGlobal('fetch', (input: string, init: RequestInit) => {
    const url = new URL(input, 'http://localhost')
    const call: Call = {
      method: init.method ?? 'GET',
      path: url.pathname.replace(/^\/api/, ''),
      params: url.searchParams,
      token: new Headers(init.headers).get('Authorization'),
      body: typeof init.body === 'string' ? JSON.parse(init.body) : undefined,
    }
    calls.push(call)
    const handler = handlers[`${call.method} ${call.path}`]
    if (!handler) return Promise.reject(new Error(`unexpected ${call.method} ${call.path}`))
    const answer = handler(call)
    if (answer instanceof Response) return Promise.resolve(answer)
    return Promise.resolve(
      answer === undefined ? new Response(null, { status: 204 }) : Response.json(answer),
    )
  })
  return calls
}
