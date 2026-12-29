export const RANGES = {
  '15m': { label: 'Last 15 minutes', minutes: 15 },
  '1h': { label: 'Last hour', minutes: 60 },
  '6h': { label: 'Last 6 hours', minutes: 6 * 60 },
  '24h': { label: 'Last 24 hours', minutes: 24 * 60 },
  '7d': { label: 'Last 7 days', minutes: 7 * 24 * 60 },
} as const

export type RangeKey = keyof typeof RANGES

export function parseRange(value: string | null, fallback: RangeKey = '1h'): RangeKey {
  return value !== null && Object.hasOwn(RANGES, value) ? (value as RangeKey) : fallback
}

/** Relative ranges are resolved when the request is made, so a refresh moves the window forward. */
export function resolveRange(range: RangeKey, now = Date.now()): { start: string; end: string } {
  const start = new Date(now - RANGES[range].minutes * 60_000)
  return { start: start.toISOString(), end: new Date(now).toISOString() }
}
