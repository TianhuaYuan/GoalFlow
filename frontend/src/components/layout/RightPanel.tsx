import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, Circle, Target, X, Zap } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../../api'
import type { Task, UsageSummary } from '../../types'

export function RightPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [usage, setUsage] = useState<UsageSummary | null>(null)
  const [todayTasks, setTodayTasks] = useState<Task[]>([])
  const [targets, setTargets] = useState<{ id: number; title: string; avg_mastery?: number | null }[]>([])
  const [interventions, setInterventions] = useState<{ id: number; kind: string; rationale: string; status: string }[]>([])
  const [actionError, setActionError] = useState('')

  useEffect(() => {
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(() => {})
    api.get<{ tasks: Task[] }>('/tasks/today').then((r) => setTodayTasks(r.tasks)).catch(() => {})
    api.get<{ targets: { id: number; title: string; avg_mastery?: number | null }[] }>('/targets').then((r) => setTargets(r.targets)).catch(() => {})
    api.get<{ interventions: { id: number; kind: string; rationale: string; status: string }[] }>('/learning/interventions').then((r) => setInterventions(r.interventions)).catch(() => {})
  }, [])

  const approve = async (id: number, approved: boolean) => {
    setActionError('')
    try {
      await api.post(`/learning/interventions/${id}/approve`, { approved })
      setInterventions((current) => current.map((item) => item.id === id ? { ...item, status: approved ? 'approved' : 'rejected' } : item))
    } catch {
      setActionError('干预操作没有成功，请稍后重试。')
    }
  }

  const overdueCount = useMemo(() => {
    const today = new Date().toISOString().slice(0, 10)
    return todayTasks.filter((task) => task.scheduled_date !== null && task.scheduled_date < today && task.status !== 'done').length
  }, [todayTasks])

  if (!open) return null

  return (
    <aside className="ow-workbench ow-workbench--open">
      <div className="ow-workbench__head">
        <div><span className="ow-eyebrow">WORKBENCH</span><strong>学习工作台</strong></div>
        <button className="ow-icon-button" onClick={onClose} aria-label="关闭学习工作台" type="button"><X size={16} /></button>
      </div>

      <div className="ow-workbench__body">
        {actionError && <div className="chat-action-error" role="alert">{actionError}</div>}
        <section className="ow-inspect-card">
          <div className="ow-inspect-card__head"><span><ListIcon /> 今日任务</span><Link to="/tasks">查看全部</Link></div>
          <div className="ow-inspect-card__metric">{todayTasks.length}<small>项任务</small></div>
          {overdueCount > 0 && <div className="ow-alert-line">{overdueCount} 项任务已逾期</div>}
          <div className="ow-task-mini-list">
            {todayTasks.length === 0 && <span className="ow-empty-line">今天还没有安排</span>}
            {todayTasks.slice(0, 5).map((task) => (
              <div className="ow-task-mini" key={task.id}>
                {task.status === 'done' ? <CheckCircle2 size={15} /> : <Circle size={15} />}
                <span className={task.status === 'done' ? 'ow-task-mini--done' : ''}>{task.title}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="ow-inspect-card">
          <div className="ow-inspect-card__head"><span><Target size={14} /> 学习目标</span><Link to="/roadmap">管理</Link></div>
          {targets.length === 0 && <span className="ow-empty-line">还没有学习目标</span>}
          <div className="ow-target-list">
            {targets.map((target) => (
              <div className="ow-target-mini" key={target.id}>
                <div><span>{target.title}</span><small>{typeof target.avg_mastery === 'number' ? `${Math.round(target.avg_mastery)}%` : '未测量'}</small></div>
                <div className="ow-progress"><i style={{ width: `${Math.min(100, Math.max(0, target.avg_mastery ?? 0))}%` }} /></div>
              </div>
            ))}
          </div>
        </section>

        {usage && (
          <section className="ow-inspect-card ow-inspect-card--usage">
            <div className="ow-inspect-card__head"><span><Zap size={14} /> Token 用量</span><Link to="/settings">详情</Link></div>
            <div className="ow-inspect-card__metric">{usage.total_tokens.toLocaleString()}<small>本月 tokens</small></div>
            <div className="ow-usage-bar"><i style={{ width: `${Math.min(100, usage.budget_used_percent)}%` }} /></div>
            <div className="ow-inspect-card__foot"><span>预算使用</span><strong>{usage.budget_used_percent}%</strong></div>
          </section>
        )}
        {interventions.filter((item) => item.status === 'draft').length > 0 && <section className="ow-inspect-card">
          <div className="ow-inspect-card__head"><span>学习干预提案</span><span className="badge">需确认</span></div>
          {interventions.filter((item) => item.status === 'draft').slice(0, 2).map((item) => <div className="ow-intervention" key={item.id}><strong>{item.kind}</strong><p>{item.rationale}</p><div className="action-row"><button className="btn btn--sm" onClick={() => approve(item.id, true)} type="button">批准</button><button className="btn btn--sm btn--ghost" onClick={() => approve(item.id, false)} type="button">拒绝</button></div></div>)}
        </section>}
      </div>
    </aside>
  )
}

function ListIcon() {
  return <span className="ow-list-icon"><i /><i /><i /></span>
}
