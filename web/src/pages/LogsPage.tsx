import { ChevronDown, ChevronRight, RefreshCw } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { useLogs } from '../api/queries'
import type { LogEntry } from '../api/schemas'
import { RangeSelect, ServiceSelect } from '../components/filters'
import { Button, Card, Empty, Field, Input, PageHeader, QueryView, Select } from '../components/ui'
import { formatPreciseTime } from '../lib/format'
import { parseRange } from '../lib/timeRange'
import { useFilters } from '../lib/useFilters'

const LEVELS = ['debug', 'info', 'warn', 'error', 'fatal']

const LEVEL_COLOR: Record<string, string> = {
  warn: 'border-warning',
  error: 'border-critical',
  fatal: 'border-critical',
  critical: 'border-critical',
}

function LogRow({ entry }: { entry: LogEntry }) {
  const [open, setOpen] = useState(false)
  const Chevron = open ? ChevronDown : ChevronRight
  const details = { ...entry.attributes, ...(entry.span_id ? { span_id: entry.span_id } : {}) }
  return (
    <li className={`border-l-2 ${LEVEL_COLOR[entry.level] ?? 'border-transparent'}`}>
      <div className="flex flex-wrap items-start gap-x-3 px-3 py-1.5 hover:bg-raised md:flex-nowrap">
        <button
          type="button"
          aria-expanded={open}
          aria-label="Details"
          onClick={() => {
            setOpen(!open)
          }}
        >
          <Chevron aria-hidden className="mt-0.5 size-4 text-muted" />
        </button>
        <time dateTime={entry.timestamp} className="shrink-0 text-muted tabular-nums">
          {formatPreciseTime(entry.timestamp)}
        </time>
        <span className="w-12 shrink-0 font-medium uppercase">{entry.level}</span>
        <span className="w-36 shrink-0 truncate text-muted" title={entry.service}>
          {entry.service}
        </span>
        <span className="min-w-0 flex-1 font-mono text-xs leading-5 break-words">
          {entry.message}
        </span>
        {entry.trace_id && (
          <Link
            to={`/traces/${entry.trace_id}`}
            title={`Trace ${entry.trace_id}`}
            className="shrink-0 font-mono text-xs leading-5 text-accent hover:underline"
          >
            {entry.trace_id.slice(0, 8)}
          </Link>
        )}
      </div>
      {open && (
        <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 px-10 pb-3 font-mono text-xs">
          {Object.entries(details).map(([key, value]) => (
            <div key={key} className="contents">
              <dt className="text-muted">{key}</dt>
              <dd className="break-all">{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </li>
  )
}

export function LogsPage() {
  const [params, setFilters] = useFilters()
  const read = (key: string) => params.get(key) ?? ''
  const filters = {
    range: parseRange(params.get('range')),
    service: read('service'),
    level: read('level'),
    text: read('text'),
    trace_id: read('trace_id'),
  }
  const logs = useLogs(filters)
  return (
    <>
      <PageHeader title="Logs" />
      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          const read = (key: string) => (form.get(key) as string).trim()
          setFilters({ text: read('text'), trace_id: read('trace_id') })
        }}
      >
        <RangeSelect
          value={filters.range}
          onChange={(value) => {
            setFilters({ range: value })
          }}
        />
        <ServiceSelect
          value={filters.service}
          onChange={(value) => {
            setFilters({ service: value })
          }}
        />
        <Field label="Level">
          <Select
            value={filters.level}
            onChange={(event) => {
              setFilters({ level: event.target.value })
            }}
          >
            <option value="">All levels</option>
            {LEVELS.map((level) => (
              <option key={level}>{level}</option>
            ))}
          </Select>
        </Field>
        <Field label="Text">
          <Input key={filters.text} name="text" defaultValue={filters.text} />
        </Field>
        <Field label="Trace ID">
          <Input
            key={filters.trace_id}
            name="trace_id"
            defaultValue={filters.trace_id}
            pattern="\s*[0-9a-fA-F]{16,32}\s*"
            title="16 to 32 hexadecimal characters"
            className="w-72 font-mono text-xs"
          />
        </Field>
        <Button type="submit" variant="primary">
          Search
        </Button>
        <Button disabled={logs.isFetching} onClick={() => void logs.refetch()}>
          <RefreshCw aria-hidden className="size-4" />
          Refresh
        </Button>
      </form>
      <QueryView query={logs}>
        {({ pages }) => {
          const entries = pages.flatMap((page) => page.entries)
          if (!entries.length) return <Empty>No log lines match these filters.</Empty>
          return (
            <>
              <Card>
                <ul className="divide-y divide-line">
                  {entries.map((entry, index) => (
                    <LogRow key={`${entry.timestamp}-${entry.span_id ?? ''}-${index}`} entry={entry} />
                  ))}
                </ul>
              </Card>
              <div className="mt-4 flex items-center justify-center gap-3 text-muted">
                {entries.length} lines, newest first
                {logs.hasNextPage && (
                  <Button
                    disabled={logs.isFetchingNextPage}
                    onClick={() => void logs.fetchNextPage()}
                  >
                    {logs.isFetchingNextPage ? 'Loading…' : 'Load older'}
                  </Button>
                )}
              </div>
            </>
          )
        }}
      </QueryView>
    </>
  )
}
