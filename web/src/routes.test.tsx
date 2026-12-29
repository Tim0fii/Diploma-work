import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'

import { refreshSession } from './api/client'
import { useSession } from './api/session'
import { routes } from './routes'
import { type Call, admin, fail, fakeApi } from './test/fakeApi'

const service = {
  name: 'order-service',
  source: 'lab',
  language: 'python',
  health: { status: 'degraded', reason: 'P95 latency 812 ms (limit 500 ms)' },
  rps: 8.2,
  error_ratio: 0.01,
  p95_ms: 812,
}
const session = { access_token: 'new-token', user: admin }
const services = () => [service]

function open(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

beforeEach(() => {
  useSession.setState({ status: 'authenticated', token: 'token', user: admin })
})

describe('session', () => {
  it('asks for a login and returns to the requested page', async () => {
    useSession.setState({ status: 'anonymous', token: null, user: null })
    let attempts = 0
    const calls = fakeApi({
      'POST /auth/login': () => (attempts++ ? session : fail(401, 'Wrong e-mail or password')),
      'GET /services': services,
      'GET /logs': () => ({ entries: [], next_before: null }),
    })
    const router = open('/logs?level=error')
    fireEvent.change(await screen.findByLabelText('E-mail'), { target: { value: 'a@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret' } })
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }))
    expect((await screen.findByRole('alert')).textContent).toBe('Wrong e-mail or password')
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }))

    await screen.findByText('No log lines match these filters.')
    expect(router.state.location.search).toBe('?level=error')
    const logs = calls.find((call) => call.path === '/logs')
    expect(logs?.token).toBe('Bearer new-token')
    expect(logs?.params.get('level')).toBe('error')
  })

  it('renews an expired access token once for parallel requests', async () => {
    const renewed = (answer: object) => (call: Call) =>
      call.token === 'Bearer new-token' ? answer : fail(401, 'expired')
    const calls = fakeApi({
      'POST /auth/refresh': () => session,
      'GET /services': renewed(services()),
      'GET /logs': renewed({ entries: [], next_before: null }),
    })
    open('/logs') // loads the log lines and the service filter at the same time
    await screen.findByText('No log lines match these filters.')
    await screen.findByRole('option', { name: 'order-service' })
    expect(calls.filter((call) => call.path === '/auth/refresh')).toHaveLength(1)
  })

  it('goes to the login page when the session cannot be renewed', async () => {
    fakeApi({
      'POST /auth/refresh': () => fail(401, 'Session expired, log in again'),
      'GET /services': () => fail(401, 'expired'),
    })
    open('/')
    expect(await screen.findByLabelText('Password')).toBeDefined()
  })

  it('keeps the session when only the refresh request fails', async () => {
    fakeApi({ 'POST /auth/refresh': () => new Response('', { status: 500 }) })
    await expect(refreshSession()).rejects.toThrow('The Sentinel API is not reachable (500)')
    expect(useSession.getState().status).toBe('authenticated')
  })
})

describe('roles', () => {
  it('hides administration from viewers', async () => {
    useSession.setState({ user: { ...admin, role: 'viewer' } })
    fakeApi({ 'GET /services': services })
    const router = open('/admin/users')
    await screen.findByText('order-service')
    expect(router.state.location.pathname).toBe('/')
    expect(screen.queryByRole('link', { name: 'Users' })).toBeNull()
  })
})

describe('services', () => {
  it('shows health with its reason', async () => {
    fakeApi({ 'GET /services': services })
    open('/')
    expect(await screen.findByText('Degraded')).toBeDefined()
    expect(screen.getByText('P95 latency 812 ms (limit 500 ms)')).toBeDefined()
    expect(screen.getByText('8.2 req/s')).toBeDefined()
  })

  it('names the telemetry backend that is down', async () => {
    fakeApi({
      'GET /services': services,
      'GET /services/order-service/metrics': () =>
        fail(503, 'Prometheus is unavailable (timed out)', 'Prometheus'),
    })
    open('/services/order-service')
    expect((await screen.findByRole('alert')).textContent).toContain('Prometheus is unavailable')
  })

  it('offers the chart data as a table with visible gaps', async () => {
    const empty = [null, null]
    fakeApi({
      'GET /services': services,
      'GET /services/order-service/metrics': () => ({
        service: 'order-service',
        step_s: 15,
        timestamps: ['2027-01-26T10:00:00Z', '2027-01-26T10:00:15Z'],
        series: {
          rps: [8, null],
          error_ratio: empty,
          p50_ms: empty,
          p95_ms: [812, null],
          p99_ms: empty,
          cpu_percent: empty,
          memory_bytes: empty,
        },
      }),
    })
    open('/services/order-service')
    expect(await screen.findAllByText('No data in this time range')).toHaveLength(3)
    fireEvent.click(screen.getByRole('button', { name: 'Show table' }))
    const [, newest, oldest] = screen.getAllByRole('row')
    expect(newest?.textContent).not.toContain('req/s')
    expect(oldest?.textContent).toContain('8 req/s')
    expect(oldest?.textContent).toContain('812 ms')
  })
})

describe('logs', () => {
  const entry = {
    timestamp: '2027-01-26T10:00:00.123456Z',
    service: 'order-service',
    level: 'error',
    message: 'order failed',
    trace_id: '0857e7a0053c90e4c6e96a1962d2d7cc',
    span_id: '9b59501ce3de5e87',
    attributes: { order_id: '7' },
  }

  it('links a log line to its trace and loads older pages in the same window', async () => {
    const calls = fakeApi({
      'GET /services': services,
      'GET /logs': ({ params }) =>
        params.has('before')
          ? { entries: [{ ...entry, message: 'older line' }], next_before: null }
          : { entries: [entry], next_before: '1798548227958336001' },
    })
    open('/logs')
    const link = await screen.findByRole('link', { name: '0857e7a0' })
    expect(link.getAttribute('href')).toBe(`/traces/${entry.trace_id}`)

    fireEvent.click(screen.getByRole('button', { name: 'Load older' }))
    await screen.findByText('older line')
    const [first, second] = calls.filter((call) => call.path === '/logs')
    expect(second?.params.get('before')).toBe('1798548227958336001')
    expect(second?.params.get('start')).toBe(first?.params.get('start'))
    expect(screen.queryByRole('button', { name: 'Load older' })).toBeNull()
  })

  it('searches by text when the form is submitted', async () => {
    const calls = fakeApi({
      'GET /services': services,
      'GET /logs': () => ({ entries: [entry], next_before: null }),
    })
    open('/logs')
    await screen.findByText('order failed')
    fireEvent.change(screen.getByLabelText('Text'), { target: { value: ' timeout ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Search' }))
    await waitFor(() => {
      expect(calls.at(-1)?.params.get('text')).toBe('timeout')
    })
  })
})

describe('trace', () => {
  it('shows the waterfall and the details of a selected span', async () => {
    const span = {
      parent_id: null,
      service: 'api-gateway',
      kind: 'server',
      offset_ms: 0,
      duration_ms: 52,
      is_error: false,
      status_message: null,
      attributes: { 'http.route': '/api/checkout' },
      events: [],
    }
    fakeApi({
      'GET /services': services,
      'GET /traces/abc': () => ({
        trace_id: 'abc',
        start: '2027-01-26T10:00:00Z',
        duration_ms: 52,
        spans: [
          { ...span, span_id: 'a', name: 'POST /api/checkout' },
          {
            ...span,
            span_id: 'b',
            parent_id: 'a',
            service: 'order-service',
            name: 'INSERT',
            is_error: true,
            status_message: 'deadlock detected',
            attributes: { 'db.system': 'postgresql' },
          },
        ],
      }),
    })
    open('/traces/abc')
    expect(await screen.findByText('/api/checkout')).toBeDefined() // root selected first
    fireEvent.click(screen.getByRole('button', { name: /INSERT/ }))
    expect(screen.getByText('deadlock detected')).toBeDefined()
    expect(screen.getByText('postgresql')).toBeDefined()

    fireEvent.click(screen.getByRole('button', { name: 'Child spans of POST /api/checkout' }))
    expect(screen.queryByRole('button', { name: /^INSERT/ })).toBeNull()
  })
})

describe('dependencies', () => {
  it('lists every edge with its state and reason', async () => {
    fakeApi({
      'GET /graph': () => ({
        nodes: [
          { name: 'order-service', kind: 'service', health: service.health },
          { name: 'shop-db', kind: 'database', health: null },
        ],
        edges: [
          {
            source: 'order-service',
            target: 'shop-db',
            rps: 23,
            error_ratio: 0,
            p95_ms: 640,
            state: 'slow',
            reason: 'p95 latency 640 ms (limit 500 ms)',
          },
        ],
      }),
    })
    open('/graph')
    const row = (await screen.findByText('p95 latency 640 ms (limit 500 ms)')).closest('tr')
    expect(row && within(row).getByText('Slow')).toBeDefined()
  })
})

describe('administration', () => {
  it('protects the own account and confirms a deactivation', async () => {
    const other = { ...admin, id: 'u2', email: 'viewer@example.com', role: 'viewer' }
    const calls = fakeApi({
      'GET /users': () => [admin, other],
      'PATCH /users/u2': () => ({ ...other, is_active: false }),
    })
    open('/admin/users')
    const row = (await screen.findByText(other.email)).closest('tr')
    if (!row) throw new Error('row not found')
    const [own] = screen.getAllByRole('button', { name: 'Deactivate' })
    expect(own).toHaveProperty('disabled', true)
    fireEvent.click(within(row).getByRole('button', { name: 'Deactivate' }))
    expect(calls.some((call) => call.method === 'PATCH')).toBe(false)
    fireEvent.click(within(row).getByRole('button', { name: /Confirm/ }))
    await waitFor(() => {
      expect(calls.find((call) => call.method === 'PATCH')?.body).toEqual({ is_active: false })
    })
  })

  it('shows a new API key once with ready-to-use settings', async () => {
    const key = {
      id: 'k1',
      name: 'shop',
      prefix: 'snt_abc',
      service_scope: null,
      created_at: '2027-01-26T10:00:00Z',
      last_used_at: null,
      revoked_at: null,
    }
    const calls = fakeApi({
      'GET /api-keys': () => [key],
      'POST /api-keys': () => ({ ...key, key: 'snt_abcdef' }),
      'DELETE /api-keys/k1': () => undefined,
    })
    open('/admin/api-keys')
    fireEvent.change(await screen.findByLabelText('Name'), { target: { value: 'shop' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create key' }))
    expect((await screen.findByRole('status')).textContent).toContain('Bearer%20snt_abcdef')
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
      name: 'shop',
      service_scope: null,
    })
    fireEvent.click(screen.getByRole('button', { name: 'Revoke' }))
    fireEvent.click(screen.getByRole('button', { name: 'Confirm: revoke' }))
    await waitFor(() => {
      expect(calls.some((call) => call.method === 'DELETE')).toBe(true)
    })
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
