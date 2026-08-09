import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { Task } from '../types'
import { PageHeader } from '../components/layout/PageHeader'

const TYPE_LABEL: Record<string, string> = {
  learn: '学习',
  quiz: '自测',
  review: '复习',
  feynman: '费曼',
}

export default function Tasks() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [overdue, setOverdue] = useState(0)
  const [loading, setLoading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const resp = await api.get<{ tasks: Task[]; overdue_count: number }>('/tasks/today')
      setTasks(resp.tasks)
      setOverdue(resp.overdue_count)
    } catch {
      /* 后端未起时静默 */
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const check = async (task: Task) => {
    const next = task.status === 'done' ? 'todo' : 'done'
    await api.put<Task>(`/tasks/${task.id}`, { status: next })
    load()
  }

  const doneCount = tasks.filter((t) => t.status === 'done').length

  return (
    <div className="page product-page product-page--tasks">
      <PageHeader eyebrow="TODAY / EXECUTION" title="今日任务" description="只保留今天真正需要完成的动作，完成一项就让系统更新后续安排。" meta={overdue > 0 ? <span className="badge badge--warn">{overdue} 项逾期</span> : undefined} />

      <div className="card">
        <div className="progress">
          <span>
            已完成 {doneCount}/{tasks.length}
          </span>
          <div className="progress__bar">
            <div
              className="progress__fill"
              style={{ width: tasks.length ? `${(doneCount / tasks.length) * 100}%` : '0%' }}
            />
          </div>
        </div>

        {loading && <div className="muted">加载中…</div>}

        {!loading && tasks.length === 0 && (
          <div className="muted">今天没有任务。先到「路线」页为你的目标生成学习计划。</div>
        )}

        <ul className="checklist">
          {tasks.map((t) => {
            const overdueTask = t.scheduled_date && t.scheduled_date < new Date().toISOString().slice(0, 10)
            return (
              <li key={t.id} className={`checklist-item${t.status === 'done' ? ' checklist-item--done' : ''}`}>
                <button
                  className={`check ${t.status === 'done' ? 'check--on' : ''}`}
                  onClick={() => check(t)}
                  aria-label={t.status === 'done' ? '标记未完成' : '标记完成'}
                >
                  {t.status === 'done' ? '✓' : ''}
                </button>
                <div className="checklist-item__body">
                  <div>
                    <span className="task-item__type">{TYPE_LABEL[t.task_type] ?? t.task_type}</span>{' '}
                    <strong>{t.title}</strong>
                    {overdueTask && <span className="badge badge--warn">逾期</span>}
                  </div>
                  {t.description && <div className="muted">{t.description}</div>}
                </div>
              </li>
            )
          })}
        </ul>
      </div>
    </div>
  )
}
