import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from 'recharts'

import { formatAxisTime, formatDateTime } from '../lib/format'
import { Card } from './ui'

export interface ChartSeries {
  name: string
  color: string
  values: (number | null)[]
}

interface Props {
  title: string
  timestamps: number[]
  series: ChartSeries[]
  format: (value: number) => string
  /** The axis reaches at least this value, so noise around zero does not look like a peak. */
  minTop: number
}

/** `t` is the timestamp, `s0`, `s1`, … are the values of the series. */
type Row = Record<string, number | null>

function Swatch({ color }: { color: string }) {
  return <span aria-hidden className="h-0.5 w-3 shrink-0" style={{ backgroundColor: color }} />
}

function ChartTooltip({
  active,
  label,
  payload,
  series,
  format,
}: TooltipContentProps & Pick<Props, 'series' | 'format'>) {
  const row = payload[0]?.payload as Row | undefined
  if (!active || !row) return null
  return (
    <div className="rounded-md border border-line bg-raised px-3 py-2 text-xs shadow-lg">
      <p className="mb-1 text-muted">{formatDateTime(Number(label))}</p>
      {series.map(({ name, color }, index) => {
        const value = row[`s${index}`] ?? null
        return (
          <p key={name} className="flex items-center gap-2">
            <Swatch color={color} />
            <span className="text-muted">{name}</span>
            <span className="ml-auto pl-3 font-medium tabular-nums">
              {value === null ? 'no data' : format(value)}
            </span>
          </p>
        )
      })}
    </div>
  )
}

/** Time series on one axis. Charts with the same time axis share their crosshair (syncId). */
export function MetricChart({ title, timestamps, series, format, minTop }: Props) {
  const rows = timestamps.map((t, row): Row => {
    const values = series.map((s, index) => [`s${index}`, s.values[row] ?? null])
    return Object.fromEntries([['t', t], ...values]) as Row
  })
  const span = (timestamps.at(-1) ?? 0) - (timestamps[0] ?? 0)
  const known = series.flatMap((s) => s.values.filter((value) => value !== null))
  const peak = known.reduce((max, value) => Math.max(max, value), 0)
  return (
    <Card className="p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-medium">{title}</h2>
        {series.length > 1 && (
          <ul className="flex gap-3 text-xs text-muted">
            {series.map(({ name, color }) => (
              <li key={name} className="flex items-center gap-1.5">
                <Swatch color={color} />
                {name}
              </li>
            ))}
          </ul>
        )}
      </div>
      {known.length === 0 ? (
        <div className="flex h-52 items-center justify-center text-muted">
          No data in this time range
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={208}>
          <LineChart data={rows} syncId="metrics" margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis
              dataKey="t"
              type="number"
              scale="time"
              domain={['dataMin', 'dataMax']}
              tickFormatter={(value: number) => formatAxisTime(value, span)}
              tick={{ fill: 'var(--color-muted)', fontSize: 11 }}
              stroke="var(--color-line)"
              tickLine={false}
              minTickGap={48}
            />
            <YAxis
              width={72}
              domain={[0, peak > minTop ? 'auto' : minTop]}
              tickFormatter={format}
              tick={{ fill: 'var(--color-muted)', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              tickCount={5}
            />
            <Tooltip
              cursor={{ stroke: 'var(--color-muted)', strokeWidth: 1 }}
              content={(props) => <ChartTooltip {...props} series={series} format={format} />}
              isAnimationActive={false}
            />
            {series.map(({ name, color }, index) => (
              <Line
                key={name}
                dataKey={`s${index}`}
                name={name}
                stroke={color}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4, stroke: 'var(--color-surface)', strokeWidth: 2 }}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      )}
    </Card>
  )
}
