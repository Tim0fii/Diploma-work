import { ChevronDown, ChevronRight, TriangleAlert } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router'
import type { z } from 'zod'

import { useTrace } from '../api/queries'
import type { Span, traceSchema } from '../api/schemas'
import { Card, PageHeader, QueryView } from '../components/ui'
import { formatDateTime, formatMs } from '../lib/format'
import { useServiceColor } from '../lib/serviceColors'
import { waterfallRows } from '../lib/waterfall'

const TICKS = [0, 0.25, 0.5, 0.75, 1]
const COLUMNS = 'grid grid-cols-[minmax(12rem,2fr)_3fr] gap-x-3'

const showValue = (value: unknown) => (typeof value === 'string' ? value : JSON.stringify(value))

function Attributes({ values }: { values: Record<string, unknown> }) {
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 font-mono text-xs">
      {Object.entries(values)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([key, value]) => (
          <div key={key} className="contents">
            <dt className="text-muted">{key}</dt>
            <dd className="break-all whitespace-pre-wrap">{showValue(value)}</dd>
          </div>
        ))}
    </dl>
  )
}

function SpanDetails({ span }: { span: Span }) {
  return (
    <Card className="p-4">
      <h2 className="font-medium break-words">{span.name}</h2>
      <p className="mb-3 text-muted">
        {span.service} · {span.kind} · {formatMs(span.duration_ms)}, starts at +
        {formatMs(span.offset_ms)}
      </p>
      {span.is_error && (
        <p className="mb-3 flex items-start gap-1.5">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-critical" />
          {span.status_message ?? 'This span failed'}
        </p>
      )}
      <Attributes values={span.attributes} />
      {span.events.map((event, index) => (
        <div key={index} className="mt-3 border-t border-line pt-3">
          <h3 className="mb-1">
            {event.name} <span className="text-muted">at +{formatMs(event.offset_ms)}</span>
          </h3>
          <Attributes values={event.attributes} />
        </div>
      ))}
    </Card>
  )
}

/** Beside the bar where there is room, otherwise inside it. All numbers are percentages. */
function durationLabel(left: number, width: number) {
  const end = left + width
  if (end <= 80) return { color: '', position: { left: `${end}%` } }
  if (left >= 20) return { color: '', position: { right: `${100 - left}%` } }
  return { color: 'font-medium text-page', position: { right: `${100 - end}%` } }
}

function Waterfall({ trace }: { trace: z.infer<typeof traceSchema> }) {
  const [collapsed, setCollapsed] = useState<ReadonlySet<string>>(new Set())
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const colorOf = useServiceColor()
  const rows = useMemo(() => waterfallRows(trace.spans, collapsed), [trace, collapsed])
  const services = [...new Set(trace.spans.map((span) => span.service))]
  const selected = trace.spans.find((span) => span.span_id === selectedId) ?? rows[0]?.span
  const total = trace.duration_ms || 1

  const toggle = (id: string) => {
    const next = new Set(collapsed)
    if (!next.delete(id)) next.add(id)
    setCollapsed(next)
  }

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_26rem]">
      <Card className="min-w-0 overflow-x-auto p-4">
        <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          {services.map((service) => (
            <li key={service} className="flex items-center gap-1.5">
              <span
                aria-hidden
                className="size-2.5 rounded-xs"
                style={{ backgroundColor: colorOf(service) }}
              />
              {service}
            </li>
          ))}
        </ul>
        <div className={`${COLUMNS} mb-1 text-xs text-muted`}>
          <span>Span</span>
          <div className="relative h-4">
            {TICKS.map((tick) => (
              <span
                key={tick}
                className="absolute whitespace-nowrap tabular-nums"
                style={{ left: `${tick * 100}%`, transform: `translateX(-${tick * 100}%)` }}
              >
                {formatMs(tick * total)}
              </span>
            ))}
          </div>
        </div>
        <ul>
          {rows.map(({ span, depth, childCount }) => {
            const left = (span.offset_ms / total) * 100
            const width = (span.duration_ms / total) * 100
            const label = durationLabel(left, width)
            const Chevron = collapsed.has(span.span_id) ? ChevronRight : ChevronDown
            const isSelected = span.span_id === selected?.span_id
            return (
              <li
                key={span.span_id}
                className={`${COLUMNS} items-center rounded-sm hover:bg-raised ${isSelected ? 'bg-raised' : ''}`}
              >
                <div
                  className="flex min-w-0 items-center gap-1"
                  style={{ paddingLeft: `${depth * 0.75}rem` }}
                >
                  {childCount > 0 ? (
                    <button
                      type="button"
                      aria-label={`Child spans of ${span.name}`}
                      aria-expanded={!collapsed.has(span.span_id)}
                      onClick={() => {
                        toggle(span.span_id)
                      }}
                    >
                      <Chevron aria-hidden className="size-4 text-muted" />
                    </button>
                  ) : (
                    <span className="w-4 shrink-0" />
                  )}
                  {span.is_error && (
                    <TriangleAlert aria-label="Error" className="size-4 shrink-0 text-critical" />
                  )}
                  <button
                    type="button"
                    aria-pressed={isSelected}
                    title={`${span.service}: ${span.name}`}
                    className="min-w-0 truncate py-1 text-left"
                    onClick={() => {
                      setSelectedId(span.span_id)
                    }}
                  >
                    {span.name} <span className="text-muted">{span.service}</span>
                  </button>
                </div>
                {/* The same target as the name button, so it is hidden from assistive technology. */}
                <div
                  aria-hidden
                  className="relative h-6 cursor-pointer"
                  onClick={() => {
                    setSelectedId(span.span_id)
                  }}
                >
                  {TICKS.map((tick) => (
                    <span
                      key={tick}
                      className="absolute inset-y-0 w-px bg-line"
                      style={{ left: `${tick * 100}%` }}
                    />
                  ))}
                  <span
                    className="absolute top-1.5 h-3 min-w-0.5 rounded-xs"
                    style={{
                      left: `${left}%`,
                      width: `${width}%`,
                      backgroundColor: colorOf(span.service),
                    }}
                  />
                  <span
                    className={`absolute top-1 px-1.5 text-xs whitespace-nowrap tabular-nums ${label.color}`}
                    style={label.position}
                  >
                    {formatMs(span.duration_ms)}
                  </span>
                </div>
              </li>
            )
          })}
        </ul>
      </Card>
      {selected && <SpanDetails span={selected} />}
    </div>
  )
}

export function TracePage() {
  const { traceId = '' } = useParams()
  const trace = useTrace(traceId)
  return (
    <>
      <PageHeader
        title="Trace"
        subtitle={<span className="font-mono text-xs break-all">{traceId}</span>}
      >
        <Link
          className="text-accent hover:underline"
          to={`/logs?${new URLSearchParams({ trace_id: traceId, range: '24h' }).toString()}`}
        >
          Logs of this trace
        </Link>
      </PageHeader>
      <QueryView query={trace}>
        {(data) => (
          <>
            <p className="mb-4 text-muted">
              {formatDateTime(data.start)} · {formatMs(data.duration_ms)} · {data.spans.length} spans
            </p>
            <Waterfall key={data.trace_id} trace={data} />
          </>
        )}
      </QueryView>
    </>
  )
}
