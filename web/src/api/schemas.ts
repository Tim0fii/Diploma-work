import { z } from 'zod'

const timestamp = z.iso.datetime({ offset: true })

export const roleSchema = z.enum(['viewer', 'engineer', 'admin'])
export type Role = z.infer<typeof roleSchema>

export const userSchema = z.object({
  id: z.string(),
  email: z.string(),
  role: roleSchema,
  is_active: z.boolean(),
  created_at: timestamp,
  last_login_at: timestamp.nullable(),
})
export type User = z.infer<typeof userSchema>

export const sessionSchema = z.object({ access_token: z.string(), user: userSchema })

export const apiKeySchema = z.object({
  id: z.string(),
  name: z.string(),
  prefix: z.string(),
  service_scope: z.string().nullable(),
  created_at: timestamp,
  last_used_at: timestamp.nullable(),
  revoked_at: timestamp.nullable(),
})
export type ApiKey = z.infer<typeof apiKeySchema>
export const createdApiKeySchema = apiKeySchema.extend({ key: z.string() })

export const healthSchema = z.object({
  status: z.enum(['healthy', 'degraded', 'down', 'unknown']),
  reason: z.string(),
})
export type Health = z.infer<typeof healthSchema>

export const serviceSchema = z.object({
  name: z.string(),
  source: z.enum(['lab', 'connected']),
  language: z.string().nullable(),
  health: healthSchema,
  rps: z.number().nullable(),
  error_ratio: z.number().nullable(),
  p95_ms: z.number().nullable(),
})
export type Service = z.infer<typeof serviceSchema>

const values = z.array(z.number().nullable())
export const serviceMetricsSchema = z.object({
  service: z.string(),
  step_s: z.number(),
  timestamps: z.array(timestamp),
  series: z.object({
    rps: values,
    error_ratio: values,
    p50_ms: values,
    p95_ms: values,
    p99_ms: values,
    cpu_percent: values,
    memory_bytes: values,
  }),
})
export type ServiceMetrics = z.infer<typeof serviceMetricsSchema>

export const logPageSchema = z.object({
  entries: z.array(
    z.object({
      timestamp,
      service: z.string(),
      level: z.string(),
      message: z.string(),
      trace_id: z.string().nullable(),
      span_id: z.string().nullable(),
      attributes: z.record(z.string(), z.string()),
    }),
  ),
  next_before: z.string().nullable(),
})
export type LogEntry = z.infer<typeof logPageSchema>['entries'][number]

export const traceSummarySchema = z.object({
  trace_id: z.string(),
  root_service: z.string(),
  root_name: z.string(),
  start: timestamp,
  duration_ms: z.number(),
  span_count: z.number(),
  error_count: z.number(),
  services: z.array(z.string()),
})
export type TraceSummary = z.infer<typeof traceSummarySchema>

const attributes = z.record(z.string(), z.unknown())
export const spanSchema = z.object({
  span_id: z.string(),
  parent_id: z.string().nullable(),
  service: z.string(),
  name: z.string(),
  kind: z.string(),
  offset_ms: z.number(),
  duration_ms: z.number(),
  is_error: z.boolean(),
  status_message: z.string().nullable(),
  attributes,
  events: z.array(z.object({ name: z.string(), offset_ms: z.number(), attributes })),
})
export type Span = z.infer<typeof spanSchema>

export const traceSchema = z.object({
  trace_id: z.string(),
  start: timestamp,
  duration_ms: z.number(),
  spans: z.array(spanSchema),
})

export const graphSchema = z.object({
  nodes: z.array(
    z.object({
      name: z.string(),
      kind: z.enum(['service', 'database', 'external']),
      health: healthSchema.nullable(),
    }),
  ),
  edges: z.array(
    z.object({
      source: z.string(),
      target: z.string(),
      rps: z.number(),
      error_ratio: z.number().nullable(),
      p95_ms: z.number().nullable(),
      state: z.enum(['ok', 'slow', 'error', 'idle']),
      reason: z.string(),
    }),
  ),
})
export type Graph = z.infer<typeof graphSchema>
export type GraphNode = Graph['nodes'][number]
export type GraphEdge = Graph['edges'][number]
