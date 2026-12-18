import dagre from '@dagrejs/dagre'
import {
  Background,
  Controls,
  type Edge,
  Handle,
  MarkerType,
  MiniMap,
  type Node,
  type NodeProps,
  Position,
  ReactFlow,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {
  BarChart3Icon,
  Building2Icon,
  FileTextIcon,
  IndianRupeeIcon,
  type LucideIcon,
  ScaleIcon,
  SigmaIcon,
  UserIcon,
  UsersIcon,
} from 'lucide-react'
import { useMemo } from 'react'
import type { Schemas } from '@/lib/api'
import { cn } from '@/lib/utils'

export type GraphData = Schemas['GraphOut']
export type GraphNode = Schemas['NodeOut']

// eslint-disable-next-line react-refresh/only-export-components
export const NODE_TYPES: Record<string, { label: string; icon: LucideIcon; color: string }> = {
  rule: { label: 'Rules', icon: ScaleIcon, color: 'var(--brand)' },
  person: { label: 'People', icon: UserIcon, color: 'var(--status-orphan)' },
  role: { label: 'Roles', icon: UsersIcon, color: 'var(--muted)' },
  document: { label: 'Memos', icon: FileTextIcon, color: 'var(--sunset-3)' },
  claim: { label: 'Claims', icon: IndianRupeeIcon, color: 'var(--status-overdue)' },
  glm_factor: { label: 'Model factors', icon: SigmaIcon, color: 'var(--status-expiring)' },
  building: { label: 'Buildings', icon: Building2Icon, color: 'var(--status-active)' },
  quote_stats: { label: 'Costs', icon: BarChart3Icon, color: 'var(--status-lapsed)' },
}
const EDGE_COLOR: Record<string, string> = {
  orphan: 'var(--status-escalated)',
  double_charge: 'var(--status-expiring)',
  mitigation: 'var(--status-active)',
  trigger: 'var(--status-overdue)',
}
const W = 190
const H = 58

type Item = Node<{ node: GraphNode; root: boolean }, 'item'>

function ItemNode({ data: { node, root }, selected }: NodeProps<Item>) {
  const t = NODE_TYPES[node.type]
  const Icon = t?.icon ?? ScaleIcon
  const left = node.status === 'left'
  return (
    <div
      className={cn(
        'flex items-center gap-2.5 border bg-surface px-3 py-2 shadow-soft',
        node.type === 'person' || node.type === 'glm_factor' ? 'rounded-full' : 'rounded-xl',
        left ? 'border-dashed border-status-escalated' : 'border-border',
        (selected || root) && 'ring-2 ring-brand',
      )}
      style={{ width: W, height: H }}
    >
      <Handle type="target" position={Position.Left} className="!opacity-0" />
      <span
        className="flex size-8 shrink-0 items-center justify-center rounded-full"
        style={{ color: t?.color, background: `color-mix(in oklab, ${t?.color ?? 'var(--muted)'} 14%, transparent)` }}
      >
        <Icon aria-hidden className="size-4" />
      </span>
      <span className="min-w-0 text-left leading-tight">
        <span className="block truncate text-xs font-semibold">{node.label}</span>
        <span className="block truncate text-[11px] text-muted">{node.sub}</span>
      </span>
      <Handle type="source" position={Position.Right} className="!opacity-0" />
    </div>
  )
}
const nodeTypes = { item: ItemNode }

function layout(data: GraphData, rootId?: string): { nodes: Item[]; edges: Edge[] } {
  const g = new dagre.graphlib.Graph()
  g.setGraph({ rankdir: 'LR', nodesep: 14, ranksep: 110 })
  g.setDefaultEdgeLabel(() => ({}))
  for (const n of data.nodes) g.setNode(n.id, { width: W, height: H })
  for (const e of data.edges) g.setEdge(e.source, e.target)
  dagre.layout(g)
  return {
    nodes: data.nodes.map((n) => {
      const p = g.node(n.id) as { x: number; y: number }
      return {
        id: n.id,
        type: 'item',
        position: { x: p.x - W / 2, y: p.y - H / 2 },
        data: { node: n, root: n.id === rootId },
        ariaLabel: `${n.label} ${n.sub}`,
      }
    }),
    edges: data.edges.map((e) => {
      const color = EDGE_COLOR[e.kind] ?? 'var(--muted)'
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label.replace(/_/g, ' ').toLowerCase(),
        style: { stroke: color, ...(e.kind === 'orphan' || e.kind === 'double_charge' ? { strokeDasharray: '6 4' } : {}) },
        labelStyle: { fill: 'var(--muted)', fontSize: 10 },
        labelBgStyle: { fill: 'var(--background)' },
        markerEnd: { type: MarkerType.ArrowClosed, color },
      }
    }),
  }
}

export function KnowledgeGraph({
  data,
  rootId,
  onSelect,
  className,
}: {
  data: GraphData
  rootId?: string
  onSelect?: (n: GraphNode) => void
  className?: string
}) {
  const { nodes, edges } = useMemo(() => layout(data, rootId), [data, rootId])
  return (
    <div className={cn('overflow-hidden rounded-xl border border-border bg-background', className)}>
      <ReactFlow
        key={nodes.map((n) => n.id).join()}
        defaultNodes={nodes}
        defaultEdges={edges}
        nodeTypes={nodeTypes}
        fitView
        minZoom={0.1}
        nodesConnectable={false}
        onNodeClick={(_, n) => onSelect?.(n.data.node)}
      >
        <Background gap={20} />
        <Controls showInteractive={false} />
        {nodes.length > 20 && <MiniMap pannable zoomable />}
      </ReactFlow>
    </div>
  )
}
