import { useEffect, useRef, useState } from 'react'
import { api, consumeSSE } from '../api'
import type { AgentRun, AgentRunDetail, AgentSSEPayload } from '../types'
import { useAutoScroll } from '../hooks/useAutoScroll'
import { useSmoothText } from '../hooks/useSmoothText'
import { ApprovalCard } from '../components/agent/ApprovalCard'
import { Worklog } from '../components/agent/Worklog'
import type { ToolCallItem } from '../components/agent/ToolCallCard'
import { PageHeader } from '../components/layout/PageHeader'
import { MetricStrip } from '../components/layout/ProductPrimitives'

type NodeState = 'pending' | 'running' | 'done'

const INTENTS = [
  { key: 'mri', label: 'MRI 盲点挖掘', desc: '并行分类错误作答 → 更新盲点画像', icon: '◔' },
  { key: 'weekly_report', label: '周报复盘', desc: '统计 + 策略演化 + 盲点 + 弱作答重判', icon: '◴' },
  { key: 'plan_generate', label: '计划生成', desc: '调研 + 规划草稿 → 人类在环审批', icon: '⌬' },
  { key: 'obsidian_export', label: 'Obsidian 导出', desc: '确定性导出结构化知识库', icon: '⇩' },
] as const

/** intent → 进度节点展示序列（worker 名 + 标签） */
const INTENT_NODES: Record<string, { node: string; label: string }[]> = {
  mri: [
    { node: 'worker_pattern_miner', label: '模式挖掘 PatternMiner' },
    { node: 'aggregate', label: '聚合' },
    { node: 'evidence_judge', label: '证据裁判 EvidenceJudge' },
  ],
  weekly_report: [
    { node: 'worker_stats', label: '统计 Stats' },
    { node: 'worker_meta_coach', label: '元教练 MetaCoach' },
    { node: 'worker_pattern_miner', label: '模式挖掘 PatternMiner' },
    { node: 'worker_mastery_judge', label: '掌握度裁判 MasteryJudge' },
    { node: 'aggregate', label: '聚合' },
    { node: 'report_consistency_judge', label: '一致性裁判 ConsistencyJudge' },
  ],
  plan_generate: [
    { node: 'worker_researcher', label: '方向调研 Researcher' },
    { node: 'research_quality_gate', label: '研究质量门 ResearchQualityGate' },
    { node: 'worker_planner', label: '规划 Planner' },
    { node: 'aggregate', label: '聚合' },
    { node: 'plan_judge', label: '计划裁判 PlanJudge' },
    { node: 'plan_gate', label: '人类在环审批' },
  ],
  obsidian_export: [
    { node: 'worker_vault', label: '库导出 Vault' },
    { node: 'aggregate', label: '聚合' },
  ],
}

const STATUS_LABEL: Record<string, string> = {
  idle: '待命',
  running: '运行中',
  awaiting_approval: '待审批',
  done: '完成',
  failed: '失败',
  cancelled: '已取消',
  recoverable: '待恢复',
}

export default function AgentStudio() {
  const [intent, setIntent] = useState<string>('mri')
  const [targetId, setTargetId] = useState('')
  const [topic, setTopic] = useState('')
  const [tier, setTier] = useState('full')
  const [run, setRun] = useState<AgentRun | null>(null)
  const [status, setStatus] = useState<string>('idle')
  const [nodeStates, setNodeStates] = useState<Record<string, NodeState>>({})
  // worker_progress → 工具/活动卡片（ToolCallCard 形态，assistant-ui/agent-ui）
  const [toolItems, setToolItems] = useState<ToolCallItem[]>([])
  const [tokens, setTokens] = useState('')
  const [approval, setApproval] = useState<AgentSSEPayload | null>(null)
  const [history, setHistory] = useState<AgentRun[]>([])
  const [error, setError] = useState('')
  const abortRef = useRef<AbortController | null>(null)
  const lastEventRef = useRef(Date.now())
  const lastEventSeqRef = useRef(0)

  const running = status === 'running' || status === 'awaiting_approval'
  // rAF 打字机平滑（精简自 assistant-ui useSmooth）
  const smoothTokens = useSmoothText(tokens, status === 'running')
  // 自动吸底 + 用户滚动锁定（精简自 lobe-chat useAutoScroll）
  const { ref: tokenBodyRef, handleScroll: tokenScroll } = useAutoScroll<HTMLDivElement>({
    deps: [smoothTokens],
    enabled: status === 'running',
  })

  const buildContext = () => {
    const ctx: Record<string, unknown> = {}
    if (targetId) ctx.target_id = Number(targetId)
    if (topic) ctx.topic = topic
    if (intent === 'obsidian_export') ctx.tier = tier
    return ctx
  }

  const loadHistory = async () => {
    try {
      const r = await api.get<{ runs: AgentRun[] }>('/agent/runs')
      setHistory(r.runs)
    } catch {
      /* 后端未起 */
    }
  }

  const refreshRun = async (runId: number) => {
    try {
      const r = await api.get<AgentRunDetail>(`/agent/runs/${runId}`)
      setRun({
        id: r.id, thread_id: r.thread_id, intent: r.intent, status: r.status,
        state_snapshot: r.state_snapshot, owner_id: r.owner_id, lease_until: r.lease_until,
        heartbeat_at: r.heartbeat_at, attempt: r.attempt, metrics: r.metrics,
        created_at: r.created_at, updated_at: r.updated_at,
      })
      setStatus(r.status)
      const latestSeq = r.events.reduce((max, event) => {
        const seq = typeof event.payload.event_seq === 'number' ? event.payload.event_seq : 0
        return Math.max(max, seq)
      }, 0)
      lastEventSeqRef.current = Math.max(lastEventSeqRef.current, latestSeq)
    } catch {
      /* noop */
    }
  }

  const handleEvent = (type: string, payload: AgentSSEPayload, streamRunId?: number) => {
    const seq = payload.event_seq
    if (typeof seq === 'number') {
      if (seq <= lastEventSeqRef.current) return
      lastEventSeqRef.current = seq
    }
    lastEventRef.current = Date.now()
    switch (type) {
      case 'node_start':
        setNodeStates((s) => ({ ...s, [payload.node ?? '']: 'running' }))
        setToolItems((items) => [
          ...items,
          {
            id: payload.event_id ?? `${payload.node ?? 'node'}-${payload.event_seq ?? Date.now()}`,
            name: payload.node ?? 'node',
            status: 'running',
            parentId: payload.parent_event_id,
            startedAt: Date.now(),
          },
        ])
        break
      case 'node_end': {
        setNodeStates((s) => ({ ...s, [payload.node ?? '']: 'done' }))
        setToolItems((items) =>
          items.map((item) =>
            item.id === payload.parent_event_id
              ? {
                  ...item,
                  status: 'complete' as const,
                  result: {
                    ...(payload.latency_ms != null ? { latency_ms: payload.latency_ms } : {}),
                    ...(payload.worker_status ? { worker_status: payload.worker_status } : {}),
                    ...(payload.evaluation ? { evaluation: payload.evaluation } : {}),
                  },
                }
              : item,
          ),
        )
        break
      }
      case 'worker_progress': {
        const role = String(payload.role ?? 'worker')
        const message = String(payload.message ?? '')
        const pct = typeof payload.pct === 'number' ? payload.pct : null
        const finished = pct !== null && pct >= 100
        setToolItems((items) => {
          const existingIndex = items.findIndex(
            (item) => item.name === role && item.parentId === payload.parent_event_id,
          )
          if (existingIndex < 0) {
            return [
              ...items,
              {
                id: payload.event_id ?? `${role}-${payload.event_seq ?? Date.now()}`,
                name: role,
                parentId: payload.parent_event_id,
                startedAt: Date.now(),
                message,
                pct,
                status: finished ? ('complete' as const) : ('running' as const),
              },
            ]
          }
          return items.map((item, index) =>
            index === existingIndex
              ? { ...item, message, pct, status: finished ? ('complete' as const) : ('running' as const) }
              : item,
          )
        })
        break
      }
      case 'token':
        setTokens((t) => t + (payload.content ?? ''))
        break
      case 'interrupt':
        setApproval(payload)
        setStatus('awaiting_approval')
        setError('')
        setToolItems((items) =>
          items.map((item) =>
            item.name === 'plan_gate' && item.status === 'running'
              ? { ...item, status: 'incomplete' as const, message: '等待人工审批' }
              : item,
          ),
        )
        if (streamRunId != null) void refreshRun(streamRunId)
        break
      case 'complete':
        break
      case 'error':
        setError(payload.detail ?? '执行出错')
        break
      case 'run_status':
        setError('')
        setStatus(payload.status ?? '')
        break
    }
  }

  const openStream = async (runId: number, retried = 0) => {
    const controller = new AbortController()
    abortRef.current = controller
    try {
      await consumeSSE(`/agent/stream/${runId}?after=${lastEventSeqRef.current}`, {
        signal: controller.signal,
        onEvent: (type, data) => handleEvent(type, data as AgentSSEPayload, runId),
      })
    } catch (err) {
      if ((err as Error).name === 'AbortError') return
      // 断连重试 1 次（cr-agent 进度面板同策略）
      if (retried === 0) {
        await new Promise((resolve) => setTimeout(resolve, 500))
        await openStream(runId, 1)
        return
      }
      setError('流式连接中断')
    } finally {
      await refreshRun(runId)
      await loadHistory()
    }
  }

  const startRun = async () => {
    setError('')
    setToolItems([])
    setTokens('')
    setApproval(null)
    setNodeStates({})
    lastEventSeqRef.current = 0
    try {
      const r = await api.post<{ run_id: number }>('/agent/run', {
        intent,
        context: buildContext(),
      })
      setRun({
        id: r.run_id, thread_id: '', intent, status: 'running',
        state_snapshot: null, created_at: null, updated_at: null,
      })
      setStatus('running')
      await openStream(r.run_id)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const decideApproval = async (approved: boolean, note: string) => {
    if (!run) return
    setApproval(null)
    setStatus('running')
    try {
      // 原 SSE 连接仍存活，会继续收到 resume 后的事件（无需重开）
      await api.post(`/agent/runs/${run.id}/approve`, { approved, note })
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const cancelRun = async () => {
    if (!run) return
    try {
      await api.post(`/agent/runs/${run.id}/cancel`)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  useEffect(() => {
    const bootstrap = async () => {
      try {
        const response = await api.get<{ runs: AgentRun[] }>('/agent/runs')
        setHistory(response.runs)
        const activeRun = response.runs.find((item) => item.status === 'running' || item.status === 'awaiting_approval')
        if (!activeRun) return

        // 页面刷新后恢复最新未结束 run，从 event log 重放，确保审批卡片和活动链路不丢。
        setRun(activeRun)
        setStatus(activeRun.status)
        setNodeStates({})
        setToolItems([])
        setTokens('')
        setApproval(null)
        lastEventSeqRef.current = 0
        await openStream(activeRun.id)
      } catch {
        /* 后端未启动时保留空状态，由用户手动启动 */
      }
    }
    void bootstrap()
    return () => abortRef.current?.abort()
  }, [])

  // 计时器防冻结：20s 无事件 → 提示连接异常（keepalive 每 ~15s 一次）
  useEffect(() => {
    const t = setInterval(() => {
      if (status === 'running' && Date.now() - lastEventRef.current > 20000) {
        setError('流式连接 20s 无事件，可能已中断')
      }
    }, 5000)
    return () => clearInterval(t)
  }, [running])

  const nodes = INTENT_NODES[intent] ?? []

  return (
    <div className="page product-page product-page--agent">
      <PageHeader eyebrow="AUTOMATION RUNS" title="自动化运行" description="观察一次计划、诊断或导出任务的过程；可以暂停、恢复、审批，并从事件记录定位问题。" meta={
        <span className={`agent-status agent-status--${status}`}>
          {STATUS_LABEL[status] ?? status}
        </span>
      } />

      <MetricStrip items={[{ label: '当前状态', value: STATUS_LABEL[status] ?? status, detail: run ? `Run #${run.id}` : '等待启动' }, { label: '事件数', value: run?.metrics?.event_count ?? 0, detail: 'SSE event log' }, { label: '尝试次数', value: run?.attempt ?? 0, detail: 'lease recovery' }, { label: '输出 token', value: run?.metrics ? run.metrics.prompt_tokens + run.metrics.completion_tokens : 0, detail: '本次运行' }]} />

      <div className="agent-layout">
        {/* 左栏：intent 选择 + 上下文 */}
        <div className="agent-side">
          <div className="card">
            <h3>任务意图</h3>
            <div className="agent-intents">
              {INTENTS.map((it) => (
                <button
                  key={it.key}
                  className={`list-item ${it.key === intent ? 'list-item--active' : ''}`}
                  onClick={() => setIntent(it.key)}
                >
                  <span className="row">
                    <span>{it.icon}</span>
                    <strong>{it.label}</strong>
                  </span>
                  <span className="muted">{it.desc}</span>
                </button>
              ))}
            </div>
            <div className="agent-ctx">
              <label className="agent-ctx__label">目标 ID（plan_generate）</label>
              <input className="input" value={targetId} onChange={(e) => setTargetId(e.target.value)} placeholder="可选" />
              <label className="agent-ctx__label">调研主题（plan_generate）</label>
              <input className="input" value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="可选，缺省用目标标题" />
              {intent === 'obsidian_export' && (
                <>
                  <label className="agent-ctx__label">导出档位</label>
                  <select className="select" value={tier} onChange={(e) => setTier(e.target.value)}>
                    <option value="full">full</option>
                    <option value="small">small</option>
                    <option value="capture">capture</option>
                  </select>
                </>
              )}
            </div>
            <div className="action-row">
              <button className="btn" onClick={startRun} disabled={running}>
                ▶ 启动
              </button>
              {running && (
                <button className="btn btn--danger" onClick={cancelRun}>
                  取消
                </button>
              )}
            </div>
            {error && <div className="error-text">⚠️ {error}</div>}
          </div>
        </div>

        {/* 中栏：进度节点 + 事件日志 */}
        <div className="card agent-main">
          <h3>学习循环阶段</h3>
          <div className="agent-nodes">
            {nodes.map(({ node, label }) => (
              <div key={node} className={`agent-node agent-node--${nodeStates[node] ?? 'pending'}`}>
                <span className="agent-node__dot" />
                <span className="agent-node__label">{label}</span>
                <span className="agent-node__tag">{node}</span>
              </div>
            ))}
          </div>

          {run?.metrics && (
            <div className="agent-metrics" aria-label="运行指标">
              <span>事件 {run.metrics.event_count}</span>
              <span>延迟 {run.metrics.latency_ms}ms</span>
              <span>Token {run.metrics.prompt_tokens + run.metrics.completion_tokens}</span>
              {run.metrics.error_count > 0 && <span className="agent-metrics__error">错误 {run.metrics.error_count}</span>}
            </div>
          )}

          {/* 审批卡内嵌对话流（CopilotKit interrupt 呈现）：待审批时就地出现在执行流中 */}
          {approval && <ApprovalCard payload={approval} onDecide={decideApproval} />}

          <div className="agent-tokens">
            <h3 className="card__label">LLM 输出流</h3>
            <div className="agent-tokens__body" ref={tokenBodyRef} onScroll={tokenScroll}>
              {smoothTokens || <span className="muted">等待 token…</span>}
              {running && <span className="agent-caret">▌</span>}
            </div>
          </div>

          <div className="agent-worklog">
            <h3 className="card__label">Capability 活动</h3>
            <Worklog items={toolItems} />
            {toolItems.length === 0 && <div className="muted">暂无活动</div>}
          </div>

          {run?.state_snapshot && status === 'done' && (
            <details className="callout">
              <summary>最终结果（state_snapshot）</summary>
              <pre className="agent-snapshot">{JSON.stringify(run.state_snapshot, null, 2)}</pre>
            </details>
          )}
        </div>
      </div>

      {/* 底栏：运行历史 */}
      <div className="card">
        <h3>运行历史</h3>
        {history.length === 0 && <div className="muted">暂无运行</div>}
        <div className="list">
          {history.map((h) => (
            <div key={h.id} className="list-item list-item--static">
              <div className="row">
                <span>#{h.id}</span>
                <strong>{h.intent}</strong>
                <span className={`agent-status agent-status--${h.status}`}>
                  {STATUS_LABEL[h.status] ?? h.status}
                </span>
              </div>
              <div className="muted">
                {h.thread_id} · {h.created_at ? new Date(h.created_at).toLocaleString() : ''}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
