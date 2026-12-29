import type { Span } from '../api/schemas'

export interface WaterfallRow {
  span: Span
  depth: number
  childCount: number
}

/** Spans in tree order (parents before children, siblings by start time) without collapsed subtrees. */
export function waterfallRows(spans: Span[], collapsed: ReadonlySet<string>): WaterfallRow[] {
  const ids = new Set(spans.map((span) => span.span_id))
  const roots: Span[] = []
  const children = new Map<string, Span[]>()
  for (const span of [...spans].sort((a, b) => a.offset_ms - b.offset_ms)) {
    // A span whose parent is missing (not exported, or still on its way) is shown as a root.
    if (span.parent_id === null || span.parent_id === span.span_id || !ids.has(span.parent_id)) {
      roots.push(span)
    } else {
      const siblings = children.get(span.parent_id)
      if (siblings) siblings.push(span)
      else children.set(span.parent_id, [span])
    }
  }
  const rows: WaterfallRow[] = []
  const visit = (span: Span, depth: number) => {
    const nested = children.get(span.span_id) ?? []
    rows.push({ span, depth, childCount: nested.length })
    if (!collapsed.has(span.span_id)) {
      for (const child of nested) visit(child, depth + 1)
    }
  }
  for (const root of roots) visit(root, 0)
  return rows
}
