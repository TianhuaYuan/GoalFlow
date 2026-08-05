import { useEffect, useMemo, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import './App.css'
import { api } from './api'
import type { Task, UsageSummary } from './types'
import ChatBox from './components/ChatBox'
import AgentStudio from './pages/AgentStudio'
import Dashboard from './pages/Dashboard'
import Export from './pages/Export'
import Feynman from './pages/Feynman'
import Insights from './pages/Insights'
import Materials from './pages/Materials'
import Quiz from './pages/Quiz'
import Revision from './pages/Revision'
import Roadmap from './pages/Roadmap'
import Settings from './pages/Settings'
import SkillGraph from './pages/SkillGraph'
import Tasks from './pages/Tasks'

const NAV = [
  { to: '/', label: '概览', icon: '▦' },
  { to: '/agent', label: 'Agent', icon: '⚡' },
  { to: '/roadmap', label: '路线', icon: '⌬' },
  { to: '/tasks', label: '任务', icon: '☑' },
  { to: '/quiz', label: '自测', icon: '✎' },
  { to: '/revision', label: '复习', icon: '↻' },
  { to: '/feynman', label: '费曼', icon: '▣' },
  { to: '/materials', label: '知识库', icon: '◫' },
  { to: '/skills', label: '图谱', icon: '⬡' },
  { to: '/insights', label: '洞察', icon: '◔' },
  { to: '/export', label: '导出', icon: '⇩' },
  { to: '/settings', label: '设置', icon: '⚙' },
]

export default function App() {
  const [usage, setUsage] = useState<UsageSummary | null>(null)
  const [rightOpen, setRightOpen] = useState(() => {
    const stored = localStorage.getItem('cortex-right-panel')
    return stored !== 'false' // 默认展开
  })
  // 学习工作台数据
  const [todayTasks, setTodayTasks] = useState<Task[]>([])
  const [targets, setTargets] = useState<{ id: number; title: string; avg_mastery: number }[]>([])

  useEffect(() => {
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(() => {})
    // 学习工作台：今日任务 + 目标进度
    api.get<{ tasks: Task[] }>('/tasks/today').then((r) => setTodayTasks(r.tasks)).catch(() => {})
    api.get<{ targets: { id: number; title: string; avg_mastery: number }[] }>('/targets').then((r) => setTargets(r.targets)).catch(() => {})
  }, [])

  useEffect(() => {
    localStorage.setItem('cortex-right-panel', rightOpen ? 'true' : 'false')
  }, [rightOpen])

  const overdueCount = useMemo(() => {
    const today = new Date().toISOString().slice(0, 10)
    return todayTasks.filter((t) => t.scheduled_date !== null && t.scheduled_date < today && t.status !== 'done').length
  }, [todayTasks])

  // M8 到期提醒：每 60s 轮询今日任务，新出现逾期任务触发桌面通知。
  // 复用 Dashboard remindMe 的 Notification 调用；权限拒绝/浏览器不支持时静默跳过。
  useEffect(() => {
    const checkOverdue = async () => {
      if (!('Notification' in window)) return
      try {
        const { tasks } = await api.get<{ tasks: Task[]; overdue_count: number }>('/tasks/today')
        const now = new Date()
        const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(
          now.getDate(),
        ).padStart(2, '0')}`
        const key = `cortex-reminded-${today}` // 当天去重：同一天同一任务只提醒一次
        const reminded = new Set<number>(JSON.parse(localStorage.getItem(key) ?? '[]'))
        const overdue = tasks.filter(
          (t) => t.scheduled_date !== null && t.scheduled_date < today && !reminded.has(t.id),
        )
        if (overdue.length === 0) return

        const notify = () => {
          for (const t of overdue) new Notification('Cortex', { body: `任务「${t.title}」已逾期` })
        }
        const perm = Notification.permission
        if (perm === 'granted') {
          notify()
        } else if (perm === 'default') {
          // 首次检测到逾期任务时才请求权限；拒绝/未定都只记集合，避免 60s 轮询反复弹窗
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
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">Cortex</div>
        <nav className="nav">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.to === '/'}
              className={({ isActive }) => `nav-item${isActive ? ' nav-item--active' : ''}`}
            >
              <span className="nav-item__icon">{n.icon}</span>
              {n.label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="main">
        <header className="topbar">
          <span className="topbar__title">本地 AI 学习规划工具</span>
          {usage && (
            <span className="usage-pill" title="本月 token 用量">
              ⚡ {usage.total_tokens.toLocaleString()} tokens
            </span>
          )}
        </header>
        <main className="content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/agent" element={<AgentStudio />} />
            <Route path="/roadmap" element={<Roadmap />} />
            <Route path="/tasks" element={<Tasks />} />
            <Route path="/quiz" element={<Quiz />} />
            <Route path="/revision" element={<Revision />} />
            <Route path="/feynman" element={<Feynman />} />
            <Route path="/materials" element={<Materials />} />
            <Route path="/skills" element={<SkillGraph />} />
            <Route path="/insights" element={<Insights />} />
            <Route path="/export" element={<Export />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </main>
      </div>

      {/* 右侧学习工作台面板（精简自 hermes-webui rightpanel，MIT，可折叠） */}
      <div className={`right-panel${rightOpen ? ' layout--right-panel-open--panel' : ''}`} data-open={rightOpen || undefined}>
        <div className="right-panel__head">
          <span>学习工作台</span>
          <button className="btn btn--sm btn--ghost" onClick={() => setRightOpen(false)} type="button">✕</button>
        </div>
        <div className="right-panel__body">
          {/* 今日任务 */}
          <div className="rp-card">
            <div className="rp-card__title">今日任务</div>
            {todayTasks.length === 0 ? (
              <div className="muted">暂无任务</div>
            ) : (
              <>
                <div className="rp-card__value">{todayTasks.length} 项</div>
                {overdueCount > 0 && <div style={{ fontSize: 12, color: 'var(--danger)', marginTop: 4 }}>{overdueCount} 项逾期</div>}
                <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 4, fontSize: 13 }}>
                  {todayTasks.slice(0, 5).map((t) => (
                    <div key={t.id} style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span style={{ width: 6, height: 6, borderRadius: '50%', background: t.status === 'done' ? 'var(--success)' : 'var(--muted)', flexShrink: 0 }} />
                      <span style={{ textDecoration: t.status === 'done' ? 'line-through' : 'none', opacity: t.status === 'done' ? 0.5 : 1 }}>{t.title}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          {/* 学习目标进度 */}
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

          {/* token 用量概览 */}
          {usage && (
            <div className="rp-card">
              <div className="rp-card__title">Token 用量</div>
              <div className="rp-card__value">{usage.total_tokens.toLocaleString()}</div>
              <div className="muted" style={{ marginTop: 4 }}>本月已用</div>
            </div>
          )}
        </div>
      </div>

      {/* 右 panel toggle 按钮 */}
      {!rightOpen && (
        <button
          className="sidebar-toggle"
          onClick={() => setRightOpen(true)}
          title="打开学习工作台"
          type="button"
        >
          ▤
        </button>
      )}

      <ChatBox />
    </div>
  )
}
