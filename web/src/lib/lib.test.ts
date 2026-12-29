import { describe, expect, it } from 'vitest'

import type { Span } from '../api/schemas'
import { formatBytes, formatMs, formatPercent, formatRps, orDash } from './format'
import { layoutGraph } from './graphLayout'
import { parseRange, resolveRange } from './timeRange'
import { waterfallRows } from './waterfall'

describe('format', () => {
  it('keeps numbers short and readable', () => {
    expect(formatMs(4.756)).toBe('4.76 ms')
    expect(formatMs(94.48)).toBe('94.5 ms')
    expect(formatMs(1534)).toBe('1.53 s')
    expect(formatPercent(0.0512)).toBe('5.12 %')
    expect(formatRps(8)).toBe('8 req/s')
    expect(formatBytes(56 * 1024 * 1024)).toBe('56 MiB')
    expect(orDash(null, formatMs)).toBe('—')
    expect(orDash(0, formatMs)).toBe('0 ms')
  })
})

describe('time range', () => {
  it('ignores unknown values from the URL', () => {
    expect(parseRange('6h')).toBe('6h')
    expect(parseRange('toString')).toBe('1h')
    expect(parseRange(null)).toBe('1h')
  })

  it('is resolved to UTC at request time', () => {
    expect(resolveRange('15m', Date.UTC(2027, 0, 26, 10))).toEqual({
      start: '2027-01-26T09:45:00.000Z',
      end: '2027-01-26T10:00:00.000Z',
    })
  })
})

describe('waterfall', () => {
  const span = (span_id: string, parent_id: string | null, offset_ms: number): Span => ({
    span_id,
    parent_id,
    offset_ms,
    service: 's',
    name: span_id,
    kind: 'server',
    duration_ms: 1,
    is_error: false,
    status_message: null,
    attributes: {},
    events: [],
  })
  const spans = [
    span('late', 'root', 9),
    span('leaf', 'early', 3),
    span('orphan', 'missing', 5),
    span('early', 'root', 2),
    span('root', null, 0),
  ]
  const shape = (collapsed: string[]) =>
    waterfallRows(spans, new Set(collapsed)).map((row) => `${'-'.repeat(row.depth)}${row.span.name}`)

  it('nests children under parents and keeps spans with a missing parent', () => {
    expect(shape([])).toEqual(['root', '-early', '--leaf', '-late', 'orphan'])
  })

  it('hides collapsed subtrees but still counts the children', () => {
    expect(shape(['early'])).toEqual(['root', '-early', '-late', 'orphan'])
    expect(waterfallRows(spans, new Set(['early']))[1]?.childCount).toBe(1)
  })
})

describe('graph layout', () => {
  const edge = (source: string, target: string) => ({ source, target })

  it('places every node right of all its callers', () => {
    const edges = [edge('user', 'gw'), edge('gw', 'a'), edge('gw', 'db'), edge('a', 'db')]
    const positions = layoutGraph(['db', 'a', 'gw', 'user'], edges)
    for (const { source, target } of edges) {
      expect(positions.get(source)?.x).toBeLessThan(positions.get(target)?.x ?? 0)
    }
  })

  it('keeps the way free for a call that skips a column', () => {
    const edges = [edge('orders', 'db'), edge('orders', 'inventory'), edge('inventory', 'db')]
    const positions = layoutGraph(['orders', 'inventory', 'db'], edges)
    expect(positions.get('orders')?.y).toBe(positions.get('db')?.y)
    expect(positions.get('inventory')?.y).not.toBe(positions.get('db')?.y)
  })

  it('handles cycles, self-calls and never overlaps nodes', () => {
    const names = ['a', 'b', 'c', 'alone']
    const edges = [edge('a', 'b'), edge('b', 'a'), edge('b', 'c'), edge('c', 'c')]
    const places = [...layoutGraph(names, edges).values()].map(({ x, y }) => `${x}/${y}`)
    expect(new Set(places).size).toBe(names.length)
  })
})
