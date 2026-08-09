import { useEffect, useMemo, useState } from 'react'
import { X } from 'lucide-react'
import { api } from '../../api'
import type { Task, UsageSummary } from '../../types'

// 右侧学习工作台：今日任务 + 学习目标进度 + token 用量。可折叠（open 由 AppShell 控制）。
// 数据获取与到期桌面通知逻辑从原 App.tsx 迁移至此，保持独立、不依赖后端必起。
export function RightPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [usage, setUsage] = useState<UsageSummary | null>(null)
  const [todayTasks, setTodayTasks] = useState<Task[]>([])
  const [targets, setTargets] = useState<{ id: number; title: string; avg_mastery: number }[]>([])

  useEffect(() => {
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(() => {})
    api.get<{ tasks: Task[] }>('/tasks/today').then((r) => setTodayTasks(r.tasks)).catch(() => {})
    api.get<{ targets: { id: number; title: string; avg_mastery: number }[] }>('/targets').then((r) => setTargets(r.targets)).catch(() => {})
  }, [])

  const overdueCount = useMemo(() => {
    const today = new Date().toISOString().slice(0, 10)
    return todayTasks.filter((t) => t.scheduled_date !== null && t.scheduled_date < today && t.status !== 'done').length
  }, [todayTasks])

  // 到期提醒：每 60s 轮询今日任务，新出现逾期任务触发桌面通知（权限拒绝时静默跳过）
  useEffect(() => {
    const checkOverdue = async () => {
      if (!('Notification' in window)) return
      try {
        const { tasks } = await api.get<{ tasks: Task[]; overdue_count: number }>('/tasks/today')
        const now = new Date()
        const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
        const key = `cortex-reminded-${today}`
        const reminded = new Set<number>(JSON.parse(localStorage.getItem(key) ?? '[]'))
        const overdue = tasks.filter((t) => t.scheduled_date !== null && t.scheduled_date < today && !reminded.has(t.id))
        if (overdue.length === 0) return
        const notify = () => {
          for (const t of overdue) new Notification('职业教练', { body: `任务「${t.title}」已逾期` })
        }
        const perm = Notification.permission
        if (perm === 'granted') notify()
        else if (perm === 'default') {
          const granted = (await Notification.requestPermission()) === 'granted'
          if (granted) notify()
        }
        overdue.forEach((t) => reminded.add(t.id))
        localStorage.setItem(key, JSON.stringify([...reminded]))
      } catch {
        /* noop：后端未启动/网络异常静默跳过 */
      }
    }
    checkOverdue()
    const timer = setInterval(checkOverdue, 60_000)
    return () => clearInterval(timer)
  }, [])

  return (
    <div className={`right-panel${open ? ' layout--right-panel-open--panel' : ''}`} data-open={open || undefined}>
      <div className="right-panel__head">
        <span>学习工作台</span>
        <button className="btn btn--sm btn--ghost" onClick={onClose} type="button" aria-label="收起学习工作台">
          <X size={16} />
        </button>
      </div>
      <div className="right-panel__body">
        <div className="rp-card">
          <div className="rp-card__title">今日任务</div>
          {todayTasks.length === 0 ? (
            <div className="muted">暂无任务</div>
          ) : (
            <>
              <div className="rp-card__value">{todayTasks.length} 项</div>
              {overdueCount > 0 && (
                <div style={{ fontSize: 12, color: 'var(--danger)', marginTop: 4 }}>{overdueCount} 项逾期</div>
              )}
              <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 4, fontSize: 13 }}>
                {todayTasks.slice(0, 5).map((t) => (
                  <div key={t.id} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span
                      style={{
                        width: 6,
                        height: 6,
                        borderRadius: '50%',
                        background: t.status === 'done' ? 'var(--success)' : 'var(--muted)',
                        flexShrink: 0,
                      }}
                    />
                    <span style={{ textDecoration: t.status === 'done' ? 'line-through' : 'none', opacity: t.status === 'done' ? 0.5 : 1 }}>
                      {t.title}
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        <div className="rp-card">
          <div className="rp-card__title">学习目标</div>
          {targets.length === 0 ? (
            <div className="muted">暂无目标</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {targets.map((t) => (
                <div key={t.id} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13 }}>
                    <span>{t.title}</span>
                    <span style={{ color: 'var(--muted)' }}>{Math.round(t.avg_mastery)}%</span>
                  </div>
                  <div style={{ height: 4, borderRadius: 2, background: 'var(--border)' }}>
                    <div style={{ height: '100%', borderRadius: 2, width: `${t.avg_mastery}%`, background: 'var(--primary)' }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {usage && (
          <div className="rp-card">
            <div className="rp-card__title">Token 用量</div>
            <div className="rp-card__value">{usage.total_tokens.toLocaleString()}</div>
            <div className="muted" style={{ marginTop: 4 }}>本月已用</div>
          </div>
        )}
      </div>
    </div>
  )
}
