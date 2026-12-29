const COLUMN_WIDTH = 280
const ROW_HEIGHT = 130

export interface Position {
  x: number
  y: number
}

/**
 * Layered left-to-right layout: every node stands one column right of its furthest caller.
 * Calls that close a cycle are ignored for the placement. A call that skips columns reserves a free
 * row in each of them, so its line does not run behind a node.
 */
export function layoutGraph(
  names: string[],
  edges: { source: string; target: string }[],
): Map<string, Position> {
  const callers = new Map(names.map((name) => [name, [] as string[]]))
  for (const { source, target } of edges) {
    if (callers.has(source)) callers.get(target)?.push(source)
  }

  const columns = new Map<string, number>()
  const visiting = new Set<string>()
  const columnOf = (name: string): number => {
    const known = columns.get(name)
    if (known !== undefined) return known
    visiting.add(name)
    const before = (callers.get(name) ?? []).filter((caller) => !visiting.has(caller)).map(columnOf)
    visiting.delete(name)
    const column = before.length ? Math.max(...before) + 1 : 0
    columns.set(name, column)
    return column
  }

  const byColumn = new Map<number, string[]>()
  const place = (name: string, column: number) => {
    byColumn.set(column, [...(byColumn.get(column) ?? []), name])
  }
  for (const { source, target } of edges) {
    if (!callers.has(source) || !callers.has(target)) continue
    for (let column = columnOf(source) + 1; column < columnOf(target); column += 1) {
      const gap = `${source}->${target}@${column}`
      callers.set(gap, [source])
      place(gap, column)
    }
  }
  // After the gaps: with the same caller, the long call gets the row at the caller's height.
  for (const name of [...names].sort()) place(name, columnOf(name))

  const positions = new Map<string, Position>()
  for (const [column, members] of [...byColumn].sort(([a], [b]) => a - b)) {
    // Order a column by the average height of its callers to avoid needless crossings.
    const height = (name: string) => {
      const ys = (callers.get(name) ?? []).flatMap((caller) => positions.get(caller)?.y ?? [])
      return ys.length ? ys.reduce((sum, y) => sum + y, 0) / ys.length : 0
    }
    const ordered = [...members].sort((a, b) => height(a) - height(b))
    ordered.forEach((name, row) => {
      const y = (row - (ordered.length - 1) / 2) * ROW_HEIGHT
      positions.set(name, { x: column * COLUMN_WIDTH, y })
    })
  }
  return new Map(names.flatMap((name) => {
    const position = positions.get(name)
    return position ? [[name, position]] : []
  }))
}
