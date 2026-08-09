import { useCallback, useEffect, useMemo, useState } from 'react'
import dagre from 'dagre'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
  type NodeTypes,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { api } from '../api'
import { PageHeader } from '../components/layout/PageHeader'
import { EmptyState, MetricStrip, Section } from '../components/layout/ProductPrimitives'

interface GNode {
  id: string
  label: string
  mastery: number
  status: string
}
interface GEdge {
  source: string
  target: string
  relation: string
}

// 节点本体通过 inline style 应用（borderColor / background），支持 var() 随主题切换
const STATUS_COLOR: Record<string, string> = {
  weak: 'var(--danger)',
  mastered: 'var(--success)',
  learning: 'var(--primary)',
  planned: 'var(--muted)',
}

// MiniMap 节点填充走 SVG fill 属性（不解析 var()），用固定类别色保证跨主题可见
const MINIMAP_COLOR: Record<string, string> = {
  weak: '#ef4444',
  mastered: '#22c55e',
  learning: '#4f8cff',
  planned: '#9ca3af',
}

/* 节点估算尺寸（dagre 分层布局需要） */
const NODE_W = 160
const NODE_H = 64

/* interface 不满足 xyflow Node 的 Record<string, unknown> 约束，用 type 别名（可获得隐式索引签名） */
type SkillNodeData = {
  label: string
  mastery: number
  status: string
}

type SkillNodeType = Node<SkillNodeData, 'skill'>

/* 自定义 node：主题名 + mastery 进度条（复用 .progress__bar）+ status 色环 */
function SkillNode({ data }: NodeProps<SkillNodeType>) {
  const color = STATUS_COLOR[data.status] ?? '#888'
  return (
    <div className="skill-node" style={{ borderColor: color }}>
      <Handle type="target" position={Position.Top} style={{ background: color }} />
      <div className="skill-node__title">{data.label}</div>
      <div className="progress__bar skill-node__bar">
        <div className="progress__fill" style={{ width: `${data.mastery}%` }} />
      </div>
      <div className="skill-node__meta">
        <span className="skill-node__status" style={{ background: color }} />
        {data.mastery}% · {data.status}
      </div>
      <Handle type="source" position={Position.Bottom} style={{ background: color }} />
    </div>
  )
}

const nodeTypes: NodeTypes = { skill: SkillNode }

export default function SkillGraph() {
  const [nodes, setNodes] = useState<GNode[]>([])
  const [edges, setEdges] = useState<GEdge[]>([])
  const [msg, setMsg] = useState('')

  const load = useCallback(async () => {
    try {
      const g = await api.get<{ nodes: GNode[]; edges: GEdge[] }>('/skills/graph')
      setNodes(g.nodes)
      setEdges(g.edges)
    } catch { /* noop */ }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const seed = async () => {
    try {
      const r = await api.post<{ created: number }>('/skills/seed')
      setMsg(`已从学习计划播种图谱：新增 ${r.created} 个主题`)
      load()
    } catch (e) {
      setMsg((e as Error).message)
    }
  }

  /* dagre 分层布局（rankdir="TB"）：边为 prerequisite 方向，自上层指向下层 */
  const rfNodes: SkillNodeType[] = useMemo(() => {
    if (nodes.length === 0) return []
    const g = new dagre.graphlib.Graph()
    g.setGraph({ rankdir: 'TB', nodesep: 24, ranksep: 44, marginx: 16, marginy: 16 })
    g.setDefaultEdgeLabel(() => ({}))
    const idByName = new Map(nodes.map((n) => [n.label, n.id]))
    nodes.forEach((n) => g.setNode(n.id, { width: NODE_W, height: NODE_H }))
    edges.forEach((e) => {
      const s = idByName.get(e.source)
      const t = idByName.get(e.target)
      if (s && t) g.setEdge(s, t)
    })
    dagre.layout(g)
    return nodes.map((n) => {
      const p = g.node(n.id)
      return {
        id: n.id,
        type: 'skill' as const,
        position: { x: p.x - NODE_W / 2, y: p.y - NODE_H / 2 },
        data: { label: n.label, mastery: Math.round(n.mastery), status: n.status },
      }
    })
  }, [nodes, edges])

  const rfEdges: Edge[] = useMemo(() => {
    const idByName = new Map(nodes.map((n) => [n.label, n.id]))
    return edges
      .filter((e) => idByName.has(e.source) && idByName.has(e.target))
      .map((e, i) => ({
        id: `e${i}`,
        source: idByName.get(e.source)!,
        target: idByName.get(e.target)!,
        label: e.relation === 'prerequisite' ? '前置' : e.relation,
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14 },
        style: { stroke: e.relation === 'prerequisite' ? 'var(--primary)' : 'var(--muted)' },
      }))
  }, [nodes, edges])

  return (
    <div className="page product-page product-page--skills">
      <PageHeader eyebrow="KNOWLEDGE GRAPH" title="能力图谱" description="用依赖关系查看知识结构，用掌握度决定下一步学习优先级。" actions={<button className="btn btn--sm" onClick={seed}>
          从计划播种
        </button>} />
      <MetricStrip items={[{ label: '知识节点', value: nodes.length, detail: '已建立主题' }, { label: '依赖关系', value: edges.length, detail: '前置约束' }, { label: '图谱状态', value: nodes.length ? 'Ready' : 'Empty', detail: nodes.length ? '可探索' : '等待播种' }, { label: '交互方式', value: 'Explore', detail: '拖拽 / 缩放' }]} />
      {msg && <div className="product-success">{msg}</div>}
      {nodes.length === 0 ? (
        <EmptyState title="图谱还没有节点" description="从当前学习计划播种主题，建立第一版知识依赖关系。" action={<button className="btn" onClick={seed}>从计划播种</button>} />
      ) : (
        <Section title="可探索的知识关系" eyebrow="INTERACTIVE MAP" description="从上游前置知识开始，向下查看当前掌握度和学习路径。"><div className="card skill-map-frame" style={{ height: 520 }}>
          <ReactFlow nodes={rfNodes} edges={rfEdges} fitView nodeTypes={nodeTypes}>
            <Background gap={16} />
            <Controls />
            <MiniMap<SkillNodeType>
              pannable
              nodeColor={(n) => MINIMAP_COLOR[n.data.status] ?? '#9ca3af'}
              nodeStrokeWidth={0}
            />
          </ReactFlow>
        </div></Section>
      )}
    </div>
  )
}
