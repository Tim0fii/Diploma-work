import { ChartLine, Table2 } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useParams } from 'react-router'

import { useServiceMetrics, useServices } from '../api/queries'
import type { ServiceMetrics } from '../api/schemas'
import { HealthBadge } from '../components/HealthBadge'
import { type ChartSeries, MetricChart } from '../components/MetricChart'
import { RangeSelect } from '../components/filters'
import { Button, Card, Cell, PageHeader, QueryView, Table } from '../components/ui'
import {
  formatBytes,
  formatDateTime,
  formatMs,
  formatPercent,
  formatRps,
  orDash,
} from '../lib/format'
import { SERIES_COLORS } from '../lib/serviceColors'
import { parseRange } from '../lib/timeRange'
import { useFilters } from '../lib/useFilters'

const MIB = 1024 * 1024
const toMiB = (bytes: number | null) => (bytes === null ? null : bytes / MIB)
const formatMiB = (value: number) => formatBytes(value * MIB)
const formatCpu = (percent: number) => formatPercent(percent / 100)

interface Chart {
  title: string
  format: (value: number) => string
  minTop: number
  series: ChartSeries[]
}

function charts({ series }: ServiceMetrics): Chart[] {
  const [first, second, third] = SERIES_COLORS
  const single = (
    title: string,
    values: (number | null)[],
    format: Chart['format'],
    minTop: number,
  ): Chart => ({
    title,
    format,
    minTop,
    series: [{ name: title, color: first, values }],
  })
  return [
    single('Requests', series.rps, formatRps, 1),
    single('Error ratio', series.error_ratio, formatPercent, 0.05),
    {
      title: 'Latency',
      format: formatMs,
      minTop: 10,
      series: [
        { name: 'p50', color: first, values: series.p50_ms },
        { name: 'p95', color: second, values: series.p95_ms },
        { name: 'p99', color: third, values: series.p99_ms },
      ],
    },
    single('CPU', series.cpu_percent, formatCpu, 4),
    // In MiB, so the axis gets round numbers.
    single('Memory', series.memory_bytes.map(toMiB), formatMiB, 40),
  ]
}

function MetricsTable({ data }: { data: ServiceMetrics }) {
  const columns = charts(data).flatMap(({ title, format, series }) =>
    series.map(({ name, values }) => ({
      name: series.length > 1 ? `${title} ${name}` : title,
      values,
      format,
    })),
  )
  const newestFirst = data.timestamps.map((timestamp, index) => ({ timestamp, index })).reverse()
  return (
    <Card>
      <Table head={['Time', ...columns.map((column) => column.name)]}>
        {newestFirst.map(({ timestamp, index }) => (
          <tr key={timestamp}>
            <Cell className="whitespace-nowrap">{formatDateTime(timestamp)}</Cell>
            {columns.map(({ name, values, format }) => (
              <Cell key={name} className="whitespace-nowrap tabular-nums">
                {orDash(values[index] ?? null, format)}
              </Cell>
            ))}
          </tr>
        ))}
      </Table>
    </Card>
  )
}

function MetricCharts({ data }: { data: ServiceMetrics }) {
  const timestamps = useMemo(() => data.timestamps.map((t) => Date.parse(t)), [data])
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      {charts(data).map((chart) => (
        <MetricChart key={chart.title} timestamps={timestamps} {...chart} />
      ))}
    </div>
  )
}

export function ServicePage() {
  const { name = '' } = useParams()
  const [params, setFilters] = useFilters()
  const range = parseRange(params.get('range'))
  const asTable = params.get('view') === 'table'
  const metrics = useServiceMetrics(name, range)
  const service = useServices().data?.find((candidate) => candidate.name === name)
  const query = new URLSearchParams({ service: name, range }).toString()
  return (
    <>
      <PageHeader
        title={name}
        subtitle={
          service && (
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className="text-ink">
                <HealthBadge status={service.health.status} />
              </span>
              {service.health.reason}
            </span>
          )
        }
      >
        <RangeSelect
          value={range}
          onChange={(value) => {
            setFilters({ range: value })
          }}
        />
        <Button
          onClick={() => {
            setFilters({ view: asTable ? '' : 'table' })
          }}
        >
          {asTable ? (
            <ChartLine aria-hidden className="size-4" />
          ) : (
            <Table2 aria-hidden className="size-4" />
          )}
          {asTable ? 'Show charts' : 'Show table'}
        </Button>
      </PageHeader>
      <p className="mb-4 flex gap-4">
        <Link className="text-accent hover:underline" to={`/logs?${query}`}>
          Logs of this service
        </Link>
        <Link className="text-accent hover:underline" to={`/traces?${query}`}>
          Traces of this service
        </Link>
      </p>
      <QueryView query={metrics}>
        {(data) => (asTable ? <MetricsTable data={data} /> : <MetricCharts data={data} />)}
      </QueryView>
    </>
  )
}
