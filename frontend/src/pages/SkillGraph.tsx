import { useCallback, useEffect, useMemo, useState } from 'react'
import { Background, Controls, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { api } from '../api'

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

const STATUS_COLOR: Record<string, string> = {
  weak: '#ef4444',
  mastered: '#22c55e',
  learning: '#2563eb',
  planned: '#888',
}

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

  const rfNodes: Node[] = useMemo(() => {
    const cols = 4
    return nodes.map((n, i) => ({
      id: n.id,
      position: { x: (i % cols) * 220, y: Math.floor(i / cols) * 110 },
      data: { label: `${n.label}\n${n.mastery}%` },
      style: {
        border: `2px solid ${STATUS_COLOR[n.status] ?? '#888'}`,
        borderRadius: 10,
        padding: 8,
        background: 'rgba(255,255,255,0.06)',
        color: 'inherit',
        fontSize: 13,
        width: 170,
      },
    }))
  }, [nodes])

  const rfEdges: Edge[] = useMemo(() => {
    const idByName = new Map(nodes.map((n) => [n.label, n.id]))
    return edges
      .filter((e) => idByName.has(e.source) && idByName.has(e.target))
      .map((e, i) => ({
        id: `e${i}`,
        source: idByName.get(e.source)!,
        target: idByName.get(e.target)!,
        label: e.relation === 'prerequisite' ? '前置' : e.relation,
        style: { stroke: '#888' },
      }))
  }, [nodes, edges])

  return (
    <div className="page">
      <div className="page__head">
        <h2 className="page__title">能力图谱</h2>
        <button className="btn btn--sm" onClick={seed}>
          从计划播种
        </button>
      </div>
      {msg && <div className="callout">{msg}</div>}
      {nodes.length === 0 ? (
        <div className="card">
          <div className="muted">图谱为空。点击"从计划播种"从你的学习计划生成主题与依赖关系。</div>
        </div>
      ) : (
        <div className="card" style={{ height: 480 }}>
          <ReactFlow nodes={rfNodes} edges={rfEdges} fitView>
            <Background gap={16} />
            <Controls />
          </ReactFlow>
        </div>
      )}
    </div>
  )
}
