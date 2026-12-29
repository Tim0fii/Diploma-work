import { RefreshCw, TriangleAlert } from 'lucide-react'
import { Link, useNavigate } from 'react-router'

import { useTraces } from '../api/queries'
import { RangeSelect, ServiceSelect } from '../components/filters'
import { Button, Card, Cell, Empty, Field, Input, PageHeader, QueryView, Table } from '../components/ui'
import { formatMs, formatPreciseTime } from '../lib/format'
import { parseRange } from '../lib/timeRange'
import { useFilters } from '../lib/useFilters'

export function TracesPage() {
  const [params, setFilters] = useFilters()
  const navigate = useNavigate()
  const filters = {
    range: parseRange(params.get('range')),
    service: params.get('service') ?? '',
    min_duration_ms: params.get('min_duration_ms') ?? '',
    errors_only: params.get('errors_only') === 'true',
  }
  const traces = useTraces(filters)
  return (
    <>
      <PageHeader title="Traces" />
      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          const form = new FormData(event.currentTarget)
          const traceId = (form.get('trace_id') as string).trim()
          if (traceId) void navigate(`/traces/${traceId}`)
          else setFilters({ min_duration_ms: form.get('min_duration_ms') as string })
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
        <Field label="Min. duration (ms)">
          <Input
            key={filters.min_duration_ms}
            name="min_duration_ms"
            type="number"
            min={0}
            max={600000}
            defaultValue={filters.min_duration_ms}
            className="w-32"
          />
        </Field>
        <Field label="Trace ID">
          <Input
            name="trace_id"
            placeholder="Open by ID"
            pattern="\s*[0-9a-fA-F]{16,32}\s*"
            title="16 to 32 hexadecimal characters"
            className="w-72 font-mono text-xs"
          />
        </Field>
        <label className="flex h-8 items-center gap-2">
          <input
            type="checkbox"
            checked={filters.errors_only}
            onChange={(event) => {
              setFilters({ errors_only: event.target.checked ? 'true' : '' })
            }}
          />
          Only errors
        </label>
        <Button type="submit" variant="primary">
          Search
        </Button>
        <Button disabled={traces.isFetching} onClick={() => void traces.refetch()}>
          <RefreshCw aria-hidden className="size-4" />
          Refresh
        </Button>
      </form>
      <QueryView query={traces}>
        {(data) => {
          if (!data.length) return <Empty>No traces match these filters.</Empty>
          const longest = Math.max(...data.map((trace) => trace.duration_ms), 1)
          return (
            <>
              <Card>
                <Table head={['Started', 'Request', 'Duration', 'Spans', 'Errors', 'Services']}>
                  {data.map((trace) => (
                    <tr key={trace.trace_id} className="hover:bg-raised">
                      <Cell className="whitespace-nowrap text-muted tabular-nums">
                        {formatPreciseTime(trace.start)}
                      </Cell>
                      <Cell>
                        <Link
                          to={`/traces/${trace.trace_id}`}
                          className="text-accent hover:underline"
                        >
                          {trace.root_name}
                        </Link>
                        <span className="ml-2 text-muted">{trace.root_service}</span>
                      </Cell>
                      <Cell className="w-48">
                        <span className="tabular-nums">{formatMs(trace.duration_ms)}</span>
                        <span
                          aria-hidden
                          className="mt-1 block h-1 rounded-r-sm bg-accent"
                          style={{ width: `${(trace.duration_ms / longest) * 100}%` }}
                        />
                      </Cell>
                      <Cell className="tabular-nums">{trace.span_count}</Cell>
                      <Cell className="tabular-nums">
                        {trace.error_count > 0 ? (
                          <span className="inline-flex items-center gap-1">
                            <TriangleAlert aria-hidden className="size-4 text-critical" />
                            {trace.error_count}
                          </span>
                        ) : (
                          '0'
                        )}
                      </Cell>
                      <Cell className="text-muted">{trace.services.join(', ')}</Cell>
                    </tr>
                  ))}
                </Table>
              </Card>
              <p className="mt-4 text-center text-muted">
                {data.length} most recent matching traces
              </p>
            </>
          )
        }}
      </QueryView>
    </>
  )
}
