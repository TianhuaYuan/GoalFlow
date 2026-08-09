import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import type { Profile, Target, UsageSummary } from '../types'

interface DailyReport {
  date: string
  tasks_done: number
  attempts: number
  correct_rate: number | null
  reviews: number
  weak_topics: string[]
  blindspot_count: number
  suggestions: string[]
}

interface Stats {
  streak: number
  badges: { key: string; name: string; description: string; unlocked: boolean }[]
  unlocked_count: number
  focus_total_seconds: number
}

export default function Dashboard() {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [target, setTarget] = useState<Target | null>(null)
  const [usage, setUsage] = useState<UsageSummary | null>(null)
  const [report, setReport] = useState<DailyReport | null>(null)
  const [note, setNote] = useState('')
  const [noteMsg, setNoteMsg] = useState('')
  const [stats, setStats] = useState<Stats | null>(null)
  const [focus, setFocus] = useState({ running: false, seconds: 0 })

  useEffect(() => {
    api.get<Profile>('/profile').then(setProfile).catch(() => {})
    api.get<{ target: Target | null }>('/targets/active').then((r) => setTarget(r.target)).catch(() => {})
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(() => {})
    api.get<DailyReport>('/reports/daily').then(setReport).catch(() => {})
    api.get<Stats>('/stats').then(setStats).catch(() => {})
  }, [])

  useEffect(() => {
    if (!focus.running) return
    const t = setInterval(() => setFocus((f) => ({ ...f, seconds: f.seconds + 1 })), 1000)
    return () => clearInterval(t)
  }, [focus.running])

  const endFocus = async () => {
    if (focus.seconds >= 10) {
      try {
        await api.post(`/stats/focus?seconds=${focus.seconds}`)
        setStats((s) => (s ? { ...s, focus_total_seconds: s.focus_total_seconds + focus.seconds } : s))
      } catch { /* noop */ }
    }
    setFocus({ running: false, seconds: 0 })
  }

  const saveNote = async () => {
    if (!note.trim()) return
    try {
      await api.post('/notes', { content: note.trim() })
      setNoteMsg('已记下，进入知识库')
      setNote('')
    } catch (e) {
      setNoteMsg((e as Error).message)
    }
  }

  const remindMe = () => {
    if ('Notification' in window) {
      Notification.requestPermission().then((perm) => {
        if (perm === 'granted') new Notification('职业教练', { body: '别忘了今天的学习任务哦' })
      })
    }
  }

  return (
    <div className="page">
      <h2 className="page__title">今日概览</h2>

      {!profile?.onboarding_done && (
        <div className="callout">
          首次使用？到 <Link to="/settings">设置</Link> 完成引导（配置 LLM → 设定目标 → 生成路线）。
        </div>
      )}

      <div className="grid-3">
        <div className="card">
          <div className="card__label">当前目标</div>
          <div className="card__value">{target?.title ?? '未设定'}</div>
        </div>
        <div className="card">
          <div className="card__label">
            累计 token
            {usage?.alert && <span className="badge badge--warn">预算预警</span>}
          </div>
          <div className="card__value">{usage ? usage.total_tokens.toLocaleString() : '—'}</div>
          {usage && usage.budget > 0 && (
            <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
              预算 {usage.budget.toLocaleString()} · 已用 {usage.budget_used_percent}%
            </div>
          )}
        </div>
        <div className="card">
          <div className="card__label">学习画像</div>
          <div className="card__value">{profile?.nickname || '未填写'}</div>
        </div>
      </div>

      <div className="card">
        <h3>常用操作</h3>
        <div className="action-row">
          <Link className="btn" to="/roadmap">生成学习路线</Link>
          <Link className="btn btn--ghost" to="/tasks">今日任务</Link>
          <button className="btn btn--ghost" onClick={remindMe}>
            开启提醒
          </button>
        </div>
      </div>

      {report && (
        <div className="card">
          <div className="page__head">
            <h3>每日复盘</h3>
            <span className="muted">{report.date}</span>
          </div>
          <div className="row" style={{ flexWrap: 'wrap', gap: 16 }}>
            <div>
              <div className="card__label">完成任务</div>
              <div className="card__value">{report.tasks_done}</div>
            </div>
            <div>
              <div className="card__label">答题正确率</div>
              <div className="card__value">
                {report.correct_rate == null ? '—' : `${Math.round(report.correct_rate * 100)}%`}
              </div>
            </div>
            <div>
              <div className="card__label">复习</div>
              <div className="card__value">{report.reviews}</div>
            </div>
            <div>
              <div className="card__label">盲区</div>
              <div className="card__value">{report.blindspot_count}</div>
            </div>
          </div>
          <ul style={{ margin: '10px 0 0', fontSize: 13, color: 'var(--muted)' }}>
            {report.suggestions.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="card">
        <div className="page__head">
          <h3>激励</h3>
          <span className="muted">连续打卡 {stats?.streak ?? 0} 天 · 徽章 {stats?.unlocked_count ?? 0}/{stats?.badges?.length ?? 0}</span>
        </div>
        <div className="row" style={{ flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
          {stats?.badges?.map((b) => (
            <span key={b.key} className={`badge ${b.unlocked ? '' : 'badge--warn'}`} title={b.description}>
              {b.unlocked ? '✓ ' : '· '}
              {b.name}
            </span>
          ))}
        </div>
        <div className="action-row" style={{ marginTop: 10 }}>
          <button
            className="btn btn--sm"
            onClick={() => (focus.running ? endFocus() : setFocus({ running: true, seconds: 0 }))}
          >
            {focus.running ? `专注中 ${focus.seconds}s · 停止并记录` : '⏱ 开始专注计时'}
          </button>
          {stats && stats.focus_total_seconds > 0 && (
            <span className="muted">累计专注 {Math.round(stats.focus_total_seconds / 60)} 分钟</span>
          )}
        </div>
      </div>

      <div className="card">
        <h3>随手记</h3>
        <p className="muted">随时记一条 → 自动整理进知识库（Obsidian 输入侧）。</p>
        <div className="row">
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="记点什么…"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && saveNote()}
          />
          <button className="btn btn--sm" onClick={saveNote}>
            记下
          </button>
        </div>
        {noteMsg && <div className="muted">{noteMsg}</div>}
      </div>
    </div>
  )
}
