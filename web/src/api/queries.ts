import {
  QueryClient,
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { z } from 'zod'

import { type RangeKey, resolveRange } from '../lib/timeRange'
import { ApiError, get, mutate } from './client'
import {
  type Role,
  apiKeySchema,
  createdApiKeySchema,
  graphSchema,
  logPageSchema,
  serviceMetricsSchema,
  serviceSchema,
  traceSchema,
  traceSummarySchema,
  userSchema,
} from './schemas'
import { useSession } from './session'

const REFRESH_MS = 15_000 // telemetry arrives every 15 s

export function createQueryClient(): QueryClient {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 5_000,
        // The API already retries its backends; only an unreachable API is worth another attempt.
        retry: (failures, error) => failures < 1 && error instanceof ApiError && error.status === 0,
      },
    },
  })
  // The next user must not see data cached for the previous one.
  useSession.subscribe((now, before) => {
    if (now.user?.id !== before.user?.id) client.clear()
  })
  return client
}

export function useServices() {
  return useQuery({
    queryKey: ['services'],
    queryFn: ({ signal }) => get('/services', z.array(serviceSchema), { signal }),
    refetchInterval: REFRESH_MS,
  })
}

export function useServiceMetrics(service: string, range: RangeKey) {
  return useQuery({
    queryKey: ['metrics', service, range],
    queryFn: ({ signal }) =>
      get(`/services/${encodeURIComponent(service)}/metrics`, serviceMetricsSchema, {
        params: { ...resolveRange(range) },
        signal,
      }),
    refetchInterval: REFRESH_MS,
    // While another range loads, keep showing the old one, but never another service's data.
    placeholderData: (previous) => (previous?.service === service ? previous : undefined),
  })
}

export interface LogFilters {
  range: RangeKey
  service: string
  level: string
  text: string
  trace_id: string
}

export function useLogs({ range, ...filters }: LogFilters) {
  return useInfiniteQuery({
    queryKey: ['logs', range, filters],
    initialPageParam: null as { start: string; end: string; before: string } | null,
    queryFn: async ({ pageParam, signal }) => {
      const window = pageParam ?? resolveRange(range)
      const params = { ...filters, ...window }
      return { ...(await get('/logs', logPageSchema, { params, signal })), window }
    },
    // Older pages keep the time window of the first one.
    getNextPageParam: ({ next_before, window }) =>
      next_before ? { start: window.start, end: window.end, before: next_before } : null,
    placeholderData: keepPreviousData,
  })
}

export interface TraceFilters {
  range: RangeKey
  service: string
  min_duration_ms: string
  errors_only: boolean
}

export function useTraces({ range, ...filters }: TraceFilters) {
  return useQuery({
    queryKey: ['traces', range, filters],
    queryFn: ({ signal }) =>
      get('/traces', z.array(traceSummarySchema), {
        params: { ...filters, ...resolveRange(range), limit: 100 },
        signal,
      }),
    placeholderData: keepPreviousData,
  })
}

export function useTrace(traceId: string) {
  return useQuery({
    queryKey: ['trace', traceId],
    queryFn: ({ signal }) => get(`/traces/${encodeURIComponent(traceId)}`, traceSchema, { signal }),
    staleTime: 60_000,
  })
}

export function useGraph() {
  return useQuery({
    queryKey: ['graph'],
    queryFn: ({ signal }) => get('/graph', graphSchema, { signal }),
    refetchInterval: REFRESH_MS,
  })
}

// --------------------------------------------------------- administration ----
export function useUsers() {
  return useQuery({
    queryKey: ['users'],
    queryFn: ({ signal }) => get('/users', z.array(userSchema), { signal }),
  })
}

export function useCreateUser() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { email: string; password: string; role: Role }) =>
      mutate('POST', '/users', userSchema, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ['users'] }),
  })
}

export function useUpdateUser() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      ...body
    }: {
      id: string
      role?: Role
      is_active?: boolean
      password?: string
    }) => mutate('PATCH', `/users/${id}`, userSchema, body),
    onSettled: () => client.invalidateQueries({ queryKey: ['users'] }),
  })
}

export function useApiKeys() {
  return useQuery({
    queryKey: ['api-keys'],
    queryFn: ({ signal }) => get('/api-keys', z.array(apiKeySchema), { signal }),
  })
}

export function useCreateApiKey() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: { name: string; service_scope: string | null }) =>
      mutate('POST', '/api-keys', createdApiKeySchema, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ['api-keys'] }),
  })
}

export function useRevokeApiKey() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => mutate('DELETE', `/api-keys/${id}`, z.undefined()),
    onSettled: () => client.invalidateQueries({ queryKey: ['api-keys'] }),
  })
}
