import { useEffect, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import './App.css'
import { api } from './api'
import type { UsageSummary } from './types'
import ChatBox from './components/ChatBox'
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

  useEffect(() => {
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(() => {})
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

      <ChatBox />
    </div>
  )
}
