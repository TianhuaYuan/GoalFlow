import { useCallback, useEffect, useMemo, useState } from 'react'
import { CalendarDays, CheckCircle2, Circle, ListChecks } from 'lucide-react'
import { api } from '../api'
import type { Task } from '../types'
import { PageHeader } from '../components/layout/PageHeader'
import { EmptyState, ErrorState, LoadingState, MetricStrip, Section } from '../components/layout/ProductPrimitives'

const TYPE_LABEL: Record<string, string> = { learn: '学习', quiz: '自测', review: '复习', feynman: '费曼' }

export default function Tasks() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [overdue, setOverdue] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const response = await api.get<{ tasks: Task[]; overdue_count: number }>('/tasks/today')
      setTasks(response.tasks); setOverdue(response.overdue_count)
    } catch (e) { setError((e as Error).message || '任务加载失败') } finally { setLoading(false) }
  }, [])
  useEffect(() => { load() }, [load])

  const toggle = async (task: Task) => {
    const next = task.status === 'done' ? 'todo' : 'done'
    setTasks((current) => current.map((item) => item.id === task.id ? { ...item, status: next } : item))
    try { await api.post<{ task: Task }>(`/tasks/${task.id}/actions`, { action: next === 'done' ? 'complete' : 'undo' }); setNotice(next === 'done' ? '任务已完成，学习事件已记录。' : '任务已恢复。') } catch (e) { setError((e as Error).message); load() }
  }

  const postpone = async (task: Task) => {
    const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10)
    try {
      const response = await api.post<{ task: Task }>(`/tasks/${task.id}/actions`, { action: 'postpone', scheduled_date: tomorrow })
      setTasks((current) => current.map((item) => item.id === task.id ? response.task : item))
      setNotice(`“${task.title}”已延期到明天。`)
    } catch (e) { setError((e as Error).message) }
  }

  const done = useMemo(() => tasks.filter((task) => task.status === 'done').length, [tasks])
  const progress = tasks.length ? Math.round((done / tasks.length) * 100) : 0

  return <div className="page product-page product-page--tasks">
    <PageHeader eyebrow="TODAY / EXECUTION" title="今日任务" description="把学习路线压缩成今天可完成的动作。完成一项，系统就会重新计算后续节奏。" meta={overdue > 0 ? <span className="badge badge--warn">{overdue} 项逾期</span> : <span className="badge">按计划进行</span>} />
    {!loading && !error && <MetricStrip items={[{ label: '今日完成', value: `${done}/${tasks.length}`, detail: `${progress}% 完成度` }, { label: '待完成', value: tasks.length - done, detail: '保持单线程推进' }, { label: '逾期', value: overdue, detail: overdue ? '建议先处理' : '无需补救' }, { label: '工作方式', value: 'Focus', detail: '完成后再切换' }]} />}
    {error && <ErrorState message={error} onRetry={load} />}
    {notice && <div className="product-success">{notice}</div>}
    <Section title="执行清单" eyebrow="NEXT ACTIONS" description="每项任务都应当能在一次专注时段内完成。">
      {loading ? <LoadingState label="正在同步今日任务" /> : tasks.length === 0 ? <EmptyState title="今天还没有任务" description="去学习路线生成一条计划，或者直接回到聊天让 Cortex 帮你安排。" icon={<CalendarDays size={18} />} /> : <div className="task-worklist">
        {tasks.map((task) => {
          const isDone = task.status === 'done'
          const isOverdue = Boolean(task.scheduled_date && task.scheduled_date < new Date().toISOString().slice(0, 10) && !isDone)
          return <article className={`task-workitem${isDone ? ' task-workitem--done' : ''}`} key={task.id}>
            <button className="task-workitem__check" onClick={() => toggle(task)} aria-label={isDone ? '标记为未完成' : '标记为完成'}><span>{isDone ? <CheckCircle2 size={19} /> : <Circle size={19} />}</span></button>
            <div className="task-workitem__body"><div className="task-workitem__title"><span className="task-item__type">{TYPE_LABEL[task.task_type] ?? task.task_type}</span><strong>{task.title}</strong>{isOverdue && <span className="badge badge--warn">逾期</span>}</div>{task.description && <p>{task.description}</p>}</div>
            <div className="task-workitem__date">{task.scheduled_date ?? '今天'}{!isDone && <button className="btn btn--ghost btn--sm" onClick={() => postpone(task)} title="延期到明天" type="button"><CalendarDays size={13} />延期</button>}</div>
          </article>
        })}
      </div>}
    </Section>
    <div className="tasks-next-note"><ListChecks size={16} /><span><strong>节奏建议：</strong>先完成最小可交付动作，再让 Agent 根据结果调整难度。</span></div>
  </div>
}
