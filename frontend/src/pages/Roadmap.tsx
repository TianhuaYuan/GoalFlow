import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Plan, Target } from '../types'

interface PlanListItem {
  id: number
  target_id: number
  target_title: string
  title: string
  description: string
  status: string
}

interface Research {
  summary: string
  directions: { name: string; description: string; resources: { title: string; platform: string; url: string }[] }[]
  order_advice: string
}

export default function Roadmap() {
  const [targets, setTargets] = useState<Target[]>([])
  const [plans, setPlans] = useState<PlanListItem[]>([])
  const [selectedTarget, setSelectedTarget] = useState<number | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [generating, setGenerating] = useState(false)
  const [usedLlm, setUsedLlm] = useState(false)
  const [error, setError] = useState('')
  const [research, setResearch] = useState<Research | null>(null)
  const [researching, setResearching] = useState(false)

  const doResearch = async () => {
    if (!selectedTarget) return
    setResearching(true)
    setError('')
    try {
      const r = await api.post<{ research: Research }>('/plans/research', { target_id: selectedTarget })
      setResearch(r.research)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setResearching(false)
    }
  }

  const load = () => {
    api.get<{ targets: Target[] }>('/targets').then((r) => {
      setTargets(r.targets)
      if (r.targets.length > 0) setSelectedTarget((prev) => prev ?? r.targets[0].id)
    }).catch(() => {})
    api.get<{ plans: PlanListItem[] }>('/plans').then((r) => setPlans(r.plans)).catch(() => {})
  }

  useEffect(load, [])

  const generate = async () => {
    if (!selectedTarget) return
    setGenerating(true)
    setError('')
    try {
      const resp = await api.post<{ plan: Plan; used_llm: boolean }>('/plans/generate', {
        target_id: selectedTarget,
      })
      setPlan(resp.plan)
      setUsedLlm(resp.used_llm)
      load()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setGenerating(false)
    }
  }

  const openPlan = async (id: number) => {
    try {
      setPlan(await api.get<Plan>(`/plans/${id}`))
      setUsedLlm(false)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const approvePlan = async (id: number) => {
    try {
      await api.post(`/plans/${id}/approve`)
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="page">
      <h2 className="page__title">学习路线</h2>

      <div className="card">
        <div className="row">
          <select
            value={selectedTarget ?? ''}
            onChange={(e) => setSelectedTarget(Number(e.target.value))}
            className="select"
          >
            {targets.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title}
              </option>
            ))}
          </select>
          <button className="btn btn--ghost" onClick={doResearch} disabled={researching || !selectedTarget}>
            {researching ? '调研中…' : '方向调研'}
          </button>
          <button className="btn" onClick={generate} disabled={generating || !selectedTarget}>
            {generating ? '生成中…' : '生成路线'}
          </button>
        </div>
        {error && <div className="error-text">{error}</div>}
      </div>

      {research && (
        <div className="card">
          <h3>方向调研</h3>
          <p className="muted">{research.summary}</p>
          {research.directions.map((d) => (
            <div key={d.name} style={{ marginTop: 10 }}>
              <strong>{d.name}</strong>
              <span className="muted"> · {d.description}</span>
              <div className="list" style={{ marginTop: 6 }}>
                {d.resources.map((r, i) => (
                  <div key={i} className="list-item list-item--static">
                    <span>
                      {r.title}
                      {r.platform && <span className="muted"> · {r.platform}</span>}
                    </span>
                    {r.url && (
                      <a className="muted" href={r.url} target="_blank" rel="noreferrer">
                        链接
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ))}
          <p className="muted" style={{ marginTop: 12 }}>
            学习顺序：{research.order_advice}
          </p>
        </div>
      )}

      {plans.length > 0 && (
        <div className="card">
          <h3>已有计划</h3>
          <div className="list">
            {plans.map((p) => (
              <div key={p.id} className="list-item">
                <button
                  style={{ flex: 1, textAlign: 'left', background: 'none', border: 'none', color: 'inherit', cursor: 'pointer' }}
                  onClick={() => openPlan(p.id)}
                >
                  <strong>{p.title}</strong>
                  <div className="muted">目标：{p.target_title}</div>
                </button>
                {p.status === 'draft' ? (
                  <button className="btn btn--sm" onClick={() => approvePlan(p.id)}>
                    审批生效
                  </button>
                ) : (
                  <span className="badge">已生效</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {plan && (
        <div className="card">
          <h3>
            {plan.title}
            {usedLlm && <span className="badge">LLM 生成</span>}
          </h3>
          <p className="muted">{plan.description}</p>
          <div className="timeline">
            {plan.stages.map((stage, i) => (
              <div key={stage.id} className="stage">
                <div className="stage__head">
                  <span className="stage__num">{i + 1}</span>
                  <div>
                    <strong>{stage.title}</strong>
                    <div className="muted">
                      {stage.duration_days} 天 · {stage.tasks.length} 个任务
                    </div>
                  </div>
                </div>
                <ul className="task-list">
                  {stage.tasks.map((t) => (
                    <li key={t.id} className={`task-item task-item--${t.status}`}>
                      <span className="task-item__type">{t.task_type}</span>
                      <span>{t.title}</span>
                      <span className="muted">{t.scheduled_date ?? ''}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
