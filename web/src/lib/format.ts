/** The API sends UTC; the browser's time zone is applied only here (NFR-05). */
const time = new Intl.DateTimeFormat('en-GB', { timeStyle: 'medium' })
const shortTime = new Intl.DateTimeFormat('en-GB', { timeStyle: 'short' })
const dateTime = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'medium' })
const dayTime = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})
const preciseTime = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  fractionalSecondDigits: 3,
})

export const TIME_ZONE = new Intl.DateTimeFormat().resolvedOptions().timeZone

export const formatTime = (value: number | string) => time.format(new Date(value))
export const formatDateTime = (value: number | string) => dateTime.format(new Date(value))
export const formatPreciseTime = (value: string) => preciseTime.format(new Date(value))

/** Axis labels: only the time for short spans, with the day for long ones. */
export function formatAxisTime(value: number, spanMs: number): string {
  return (spanMs > 24 * 3600_000 ? dayTime : shortTime).format(new Date(value))
}

function significant(value: number): string {
  const digits = Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 10 ? 1 : 2
  return Number(value.toFixed(digits)).toString()
}

export const formatRps = (value: number) => `${significant(value)} req/s`
export const formatPercent = (ratio: number) => `${significant(ratio * 100)} %`
export const formatMs = (ms: number) =>
  ms >= 1000 ? `${significant(ms / 1000)} s` : `${significant(ms)} ms`

export function formatBytes(bytes: number): string {
  const units = ['B', 'KiB', 'MiB', 'GiB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${significant(value)} ${units[unit] ?? ''}`
}

/** Placeholder for values that have no data. */
export function orDash(value: number | null, format: (value: number) => string): string {
  return value === null ? '—' : format(value)
}
