import '@xyflow/react/dist/style.css'

import {
  Background,
  Controls,
  type Edge,
  Handle,
  MarkerType,
  type Node,
  type NodeProps,
  Position,
  ReactFlow,
} from '@xyflow/react'
import { CircleCheck, CircleDashed, CircleX, Clock, Database, Globe, Server } from 'lucide-react'
import { useMemo } from 'react'
import { useNavigate } from 'react-router'

import { useGraph } from '../api/queries'
import type { Graph, GraphEdge, GraphNode } from '../api/schemas'
import { HealthBadge } from '../components/HealthBadge'
import { Card, Cell, Empty, PageHeader, QueryView, Table } from '../components/ui'
import { formatMs, formatPercent, formatRps, orDash } from '../lib/format'
import { layoutGraph } from '../lib/graphLayout'

const KIND = {
  service: { icon: Server, label: 'Service' },
  database: { icon: Database, label: 'Database' },
  external: { icon: Globe, label: 'External, no telemetry' },
}

const STATE = {
  ok: { icon: CircleCheck, color: 'var(--color-good)', label: 'OK' },
  slow: { icon: Clock, color: 'var(--color-warning)', label: 'Slow' },
  error: { icon: CircleX, color: 'var(--color-critical)', label: 'Errors' },
  idle: { icon: CircleDashed, color: 'var(--color-muted)', label: 'Idle' },
}

type FlowNode = Node<{ node: GraphNode }, 'service'>

function ServiceNode({ data: { node } }: NodeProps<FlowNode>) {
  const { icon: Icon, label } = KIND[node.kind]
  return (
    <div className="w-44 rounded-lg border border-line bg-surface p-3 text-xs" title={node.health?.reason}>
      <Handle type="target" position={Position.Left} className="invisible" />
      <p className="flex items-center gap-2 text-sm font-medium">
        <Icon aria-hidden className="size-4 shrink-0 text-muted" />
        <span className="truncate">{node.name}</span>
      </p>
      <div className="mt-1 text-muted">
        {node.health ? <HealthBadge status={node.health.status} /> : label}
      </div>
      <Handle type="source" position={Position.Right} className="invisible" />
    </div>
  )
}

const nodeTypes = { service: ServiceNode }

function edgeLabel(edge: GraphEdge): string {
  const p95 = orDash(edge.p95_ms, formatMs)
  // The state is written out, so it does not depend on the line colour alone.
  switch (edge.state) {
    case 'idle':
      return 'idle'
    case 'error':
      return `${orDash(edge.error_ratio, formatPercent)} errors`
    case 'slow':
      return `slow, ${p95}`
    case 'ok':
      return `${formatRps(edge.rps)}, ${p95}`
  }
}

function toFlow({ nodes, edges }: Graph): { nodes: FlowNode[]; edges: Edge[] } {
  const positions = layoutGraph(
    nodes.map((node) => node.name),
    edges,
  )
  return {
    nodes: nodes.map((node) => ({
      id: node.name,
      type: 'service',
      position: positions.get(node.name) ?? { x: 0, y: 0 },
      data: { node },
    })),
    edges: edges.map((edge) => {
      const { color } = STATE[edge.state]
      return {
        id: `${edge.source}->${edge.target}`,
        source: edge.source,
        target: edge.target,
        label: edgeLabel(edge),
        markerEnd: { type: MarkerType.ArrowClosed, color },
        style: {
          stroke: color,
          strokeWidth: 2,
          ...(edge.state === 'idle' ? { strokeDasharray: '4 4' } : {}),
        },
        labelStyle: { fill: 'var(--color-ink)', fontSize: 12 },
        labelBgStyle: { fill: 'var(--color-page)' },
      }
    }),
  }
}

function GraphView({ graph }: { graph: Graph }) {
  const navigate = useNavigate()
  const flow = useMemo(() => toFlow(graph), [graph])
  return (
    <>
      <Card className="h-[30rem] overflow-hidden">
        <ReactFlow
          // A new service changes the layout, so the view has to be fitted again.
          key={graph.nodes.map((node) => node.name).join()}
          nodes={flow.nodes}
          edges={flow.edges}
          nodeTypes={nodeTypes}
          nodesDraggable={false}
          nodesConnectable={false}
          fitView
          fitViewOptions={{ maxZoom: 1 }}
          onNodeClick={(_, { data: { node } }) => {
            if (node.kind === 'service') void navigate(`/services/${encodeURIComponent(node.name)}`)
          }}
        >
          <Background color="var(--color-line)" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </Card>
      <Card className="mt-4">
        <Table head={['Caller', 'Callee', 'State', 'Calls', 'Errors', 'p95 latency', 'Why']}>
          {graph.edges.map((edge) => {
            const { icon: Icon, color, label } = STATE[edge.state]
            return (
              <tr key={`${edge.source}->${edge.target}`}>
                <Cell>{edge.source}</Cell>
                <Cell>{edge.target}</Cell>
                <Cell>
                  <span className="inline-flex items-center gap-1.5">
                    <Icon aria-hidden className="size-4" style={{ color }} />
                    {label}
                  </span>
                </Cell>
                <Cell className="whitespace-nowrap tabular-nums">{formatRps(edge.rps)}</Cell>
                <Cell className="tabular-nums">{orDash(edge.error_ratio, formatPercent)}</Cell>
                <Cell className="tabular-nums">{orDash(edge.p95_ms, formatMs)}</Cell>
                <Cell className="text-muted">{edge.reason}</Cell>
              </tr>
            )
          })}
        </Table>
      </Card>
    </>
  )
}

export function GraphPage() {
  const graph = useGraph()
  return (
    <>
      <PageHeader
        title="Dependencies"
        subtitle="Calls between services in the last 2 minutes, derived from traces"
      />
      <QueryView query={graph}>
        {(data) =>
          data.nodes.length ? (
            <GraphView graph={data} />
          ) : (
            <Empty>No calls between services were traced in the last hour.</Empty>
          )
        }
      </QueryView>
    </>
  )
}
