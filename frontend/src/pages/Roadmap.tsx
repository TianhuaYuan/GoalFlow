import { useEffect, useState } from 'react'
import { CalendarPlus } from 'lucide-react'
import { api } from '../api'
import type {
  CalibrationRecommendation,
  CalibrationResult,
  Plan,
  Target,
  TargetProgress,
} from '../types'
import { PageHeader } from '../components/layout/PageHeader'
import { MetricStrip } from '../components/layout/ProductPrimitives'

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

const fieldLabel = (field: string): string => {
  switch (field) {
    case 'deadline':
      return '截止期限'
    case 'acceptance_criteria':
      return '验收标准'
    case 'title':
      return '目标标题'
    default:
      return field
  }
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
  const [acceptanceDraft, setAcceptanceDraft] = useState('')
  const [editingAcceptance, setEditingAcceptance] = useState(false)
  const [savingAcceptance, setSavingAcceptance] = useState(false)
  const [calibration, setCalibration] = useState<CalibrationResult | null>(null)
  const [calibrating, setCalibrating] = useState(false)
  const [applying, setApplying] = useState<string | null>(null)

  const loadPlan = async (id: number) => {
    setPlan(await api.get<Plan>(`/plans/${id}`))
  }

  const addTaskToToday = async (taskId: number) => {
    setApplying(`task-${taskId}`)
    try {
      await api.put(`/tasks/${taskId}`, { status: 'todo', scheduled_date: new Date().toISOString().slice(0, 10) })
      if (plan) await loadPlan(plan.id)
    } catch (e) { setError((e as Error).message) } finally { setApplying(null) }
  }

  const currentTarget = targets.find((t) => t.id === selectedTarget) ?? null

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

  // 切换目标时重置验收标准草稿与校准面板
  useEffect(() => {
    const t = targets.find((x) => x.id === selectedTarget)
    setAcceptanceDraft(t?.acceptance_criteria ?? '')
    setEditingAcceptance(false)
    setCalibration(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedTarget])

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

  const saveAcceptance = async () => {
    if (!selectedTarget) return
    setSavingAcceptance(true)
    setError('')
    try {
      await api.put(`/targets/${selectedTarget}`, { acceptance_criteria: acceptanceDraft })
      const r = await api.get<{ targets: Target[] }>('/targets')
      setTargets(r.targets)
      setEditingAcceptance(false)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSavingAcceptance(false)
    }
  }

  const doCalibrate = async () => {
    if (!selectedTarget) return
    setCalibrating(true)
    setError('')
    try {
      const progress = await api.get<TargetProgress>(`/targets/${selectedTarget}/progress`)
      const calib = await api.post<CalibrationResult>(`/targets/${selectedTarget}/calibrate`)
      setCalibration({ ...calib, progress })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setCalibrating(false)
    }
  }

  const applyCalibration = async (rec: CalibrationRecommendation) => {
    if (!selectedTarget || rec.suggested === null) return
    setApplying(rec.field)
    setError('')
    try {
      await api.post(`/targets/${selectedTarget}/apply-calibration`, {
        field: rec.field,
        value: rec.suggested,
      })
      const r = await api.get<{ targets: Target[] }>('/targets')
      setTargets(r.targets)
      setCalibration(null)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setApplying(null)
    }
  }

  return (
    <div className="page product-page product-page--roadmap">
      <PageHeader eyebrow="GOAL TO PLAN" title="学习路线" description="把目标、验收标准、研究方向和可执行任务连成一条可校准的路径。" />

      <MetricStrip items={[{ label: '学习目标', value: targets.length, detail: '可切换目标' }, { label: '已有计划', value: plans.length, detail: '草稿与生效' }, { label: '当前阶段', value: plan ? plan.stages.length : '—', detail: plan ? '个阶段' : '尚未生成' }, { label: '校准方式', value: 'Evidence', detail: '进度驱动' }]} />

      <div className="card roadmap-commandbar">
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

      {currentTarget && (
        <div className="card roadmap-target-card">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <h3 style={{ margin: 0 }}>{currentTarget.title}</h3>
            <div className="row">
              <span className="badge">{currentTarget.is_active ? '激活中' : currentTarget.status}</span>
              <button className="btn btn--ghost btn--sm" onClick={doCalibrate} disabled={calibrating}>
                {calibrating ? '校准中…' : '目标校准'}
              </button>
            </div>
          </div>
          <p className="muted">{currentTarget.description}</p>
          <div className="muted">期限：{currentTarget.deadline ?? '未设置'}</div>

          <div style={{ marginTop: 10 }}>
            <strong>验收标准</strong>
            {editingAcceptance ? (
              <div style={{ marginTop: 6 }}>
                <textarea
                  className="select"
                  value={acceptanceDraft}
                  onChange={(e) => setAcceptanceDraft(e.target.value)}
                  rows={3}
                  style={{ width: '100%', resize: 'vertical' }}
                />
                <div className="row" style={{ marginTop: 6 }}>
                  <button className="btn btn--sm" onClick={saveAcceptance} disabled={savingAcceptance}>
                    {savingAcceptance ? '保存中…' : '保存'}
                  </button>
                  <button className="btn btn--ghost btn--sm" onClick={() => setEditingAcceptance(false)}>
                    取消
                  </button>
                </div>
              </div>
            ) : (
              <div className="row" style={{ marginTop: 6 }}>
                <span className="muted" style={{ flex: 1 }}>
                  {currentTarget.acceptance_criteria ?? '未设置，点击编辑补充可量化的验收标准'}
                </span>
                <button
                  className="btn btn--ghost btn--sm"
                  onClick={() => {
                    setAcceptanceDraft(currentTarget.acceptance_criteria ?? '')
                    setEditingAcceptance(true)
                  }}
                >
                  编辑
                </button>
              </div>
            )}
          </div>

          {calibration && (
            <div style={{ marginTop: 12 }}>
              <h4 style={{ margin: '8px 0' }}>进度快照</h4>
              <div className="row" style={{ flexWrap: 'wrap', gap: 6 }}>
                <span className="chip">
                  任务 {calibration.progress.done_tasks}/{calibration.progress.total_tasks}
                </span>
                <span className="chip">
                  阶段 {calibration.progress.stages_done}/{calibration.progress.total_stages}
                </span>
                {calibration.progress.avg_mastery !== null && (
                  <span className="chip">平均掌握度 {calibration.progress.avg_mastery}</span>
                )}
                {calibration.progress.days_left !== null && (
                  <span className="chip">剩余 {calibration.progress.days_left} 天</span>
                )}
              </div>

              <h4 style={{ margin: '12px 0 8px' }}>校准建议</h4>
              {calibration.recommendations.length === 0 ? (
                <p className="muted">暂无校准建议</p>
              ) : (
                <div className="list">
                  {calibration.recommendations.map((rec, i) => (
                    <div key={i} className="list-item list-item--static">
                      <div style={{ flex: 1 }}>
                        <strong>{fieldLabel(rec.field)}</strong>
                        <div className="muted">{rec.reason}</div>
                        {rec.current !== null && <div className="muted">当前：{rec.current}</div>}
                        {rec.suggested !== null && rec.suggested !== rec.current && (
                          <div style={{ marginTop: 2 }}>建议：{rec.suggested}</div>
                        )}
                      </div>
                      {rec.field !== 'status' && rec.suggested !== null && rec.suggested !== rec.current && (
                        <button
                          className="btn btn--sm"
                          onClick={() => applyCalibration(rec)}
                          disabled={applying === rec.field}
                        >
                          {applying === rec.field ? '应用…' : '应用'}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {research && (
        <div className="card roadmap-research-card">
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
        <div className="card roadmap-history-card">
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
        <div className="card roadmap-plan-card">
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
                      {t.status !== 'done' && <button className="btn btn--ghost btn--sm" onClick={() => addTaskToToday(t.id)} disabled={applying === `task-${t.id}`} type="button"><CalendarPlus size={13} />加入今日</button>}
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
