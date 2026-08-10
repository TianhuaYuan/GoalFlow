import { useEffect, useState, type ReactNode } from 'react'
import { ArrowUpRight, CheckCircle2, Clock3, ListTodo, MessageSquare, Orbit, Sparkles, Target as TargetIcon, Zap } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { ErrorState } from '../components/layout/ProductPrimitives'
import type { Profile, Target, Task, UsageSummary } from '../types'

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
  const [nextTask, setNextTask] = useState<Task | null>(null)
  const [loadError, setLoadError] = useState('')

  useEffect(() => {
    const fail = (error: unknown) => setLoadError((error as Error).message || '学习概览加载失败')
    api.get<Profile>('/profile').then(setProfile).catch(fail)
    api.get<{ target: Target | null }>('/targets/active').then((r) => setTarget(r.target)).catch(fail)
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(fail)
    api.get<DailyReport>('/reports/daily').then(setReport).catch(fail)
    api.get<Stats>('/stats').then(setStats).catch(fail)
    api.get<{ tasks: Task[] }>('/tasks/today').then((r) => setNextTask(r.tasks.find((task) => task.status !== 'done') ?? null)).catch(fail)
  }, [])

  useEffect(() => {
    if (!focus.running) return
    const timer = setInterval(() => setFocus((current) => ({ ...current, seconds: current.seconds + 1 })), 1000)
    return () => clearInterval(timer)
  }, [focus.running])

  const endFocus = async () => {
    if (focus.seconds >= 10) {
      try {
        await api.post(`/stats/focus?seconds=${focus.seconds}`)
        setStats((current) => current ? { ...current, focus_total_seconds: current.focus_total_seconds + focus.seconds } : current)
      } catch { /* noop */ }
    }
    setFocus({ running: false, seconds: 0 })
  }

  const saveNote = async () => {
    if (!note.trim()) return
    try {
      await api.post('/notes', { content: note.trim() })
      setNoteMsg('已保存到知识库')
      setNote('')
    } catch (error) {
      setNoteMsg((error as Error).message)
    }
  }

  const remindMe = () => {
    if ('Notification' in window) {
      Notification.requestPermission().then((permission) => {
        if (permission === 'granted') new Notification('Cortex', { body: '今天的学习任务还在等你' })
      })
    }
  }

  return (
    <div className="page ow-home">
      <section className="ow-home__intro">
        <div>
          <span className="ow-eyebrow">PERSONAL LEARNING RUNTIME</span>
          <h1>今天从哪里开始？</h1>
          <p>{profile?.nickname ? `${profile.nickname}，` : ''}把注意力放在下一步，Cortex 帮你保留上下文。</p>
        </div>
        <div className="ow-home__date"><Clock3 size={14} /> {new Date().toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'short' })}</div>
      </section>
      {loadError && <ErrorState message={loadError} onRetry={() => window.location.reload()} />}

      {!profile?.onboarding_done && (
        <div className="ow-onboarding-strip">
          <span className="ow-onboarding-strip__icon"><Sparkles size={16} /></span>
          <span><strong>先完成你的学习画像</strong><small>配置 Provider、设定目标，Agent 才能开始工作</small></span>
          <Link to="/settings">去设置 <ArrowUpRight size={14} /></Link>
        </div>
      )}

      <section className="ow-home__hero">
        <div className="ow-home__hero-copy">
          <span className="ow-eyebrow">CURRENT TRACK</span>
          <h2>{nextTask?.title ?? target?.title ?? '还没有学习主线'}</h2>
          <p>{nextTask ? (nextTask.description || '完成这一个最小动作，再根据结果调整后续计划。') : (target?.description ?? '先设定一个目标，Cortex 会把它拆成可执行的路线和今天的任务。')}</p>
          <div className="ow-home__hero-actions">
            <Link className="btn" to={nextTask ? '/tasks' : (target ? '/roadmap' : '/settings')}>{nextTask ? '去完成下一步' : (target ? '继续学习' : '设定目标')} <ArrowUpRight size={15} /></Link>
            <Link className="ow-text-link" to="/agent">打开 Agent Studio <ArrowUpRight size={14} /></Link>
          </div>
        </div>
        <div className="ow-home__hero-orbit"><Orbit size={116} strokeWidth={0.8} /><i /><i /><i /></div>
      </section>

      <section className="ow-metric-grid" aria-label="学习概览">
        <Metric label="已完成任务" value={report ? String(report.tasks_done) : '—'} note="今日" icon={<CheckCircle2 size={16} />} />
        <Metric label="连续学习" value={`${stats?.streak ?? 0}`} note="天" icon={<Zap size={16} />} />
        <Metric label="认知盲区" value={report ? String(report.blindspot_count) : '—'} note="待处理" icon={<TargetIcon size={16} />} />
        <Metric label="Token 用量" value={usage ? usage.total_tokens.toLocaleString() : '—'} note={usage ? `${usage.budget_used_percent}% 预算` : '本月'} icon={<Sparkles size={16} />} />
      </section>

      <div className="ow-home-grid">
        <section className="card ow-home-panel">
          <div className="ow-panel-heading"><div><span className="ow-eyebrow">DAILY REVIEW</span><h3>今天的复盘</h3></div><Link to="/insights" className="ow-text-link">查看洞察 <ArrowUpRight size={14} /></Link></div>
          {report ? (
            <>
              <div className="ow-review-stats">
                <div><strong>{report.tasks_done}</strong><span>完成任务</span></div>
                <div><strong>{report.correct_rate == null ? '—' : `${Math.round(report.correct_rate * 100)}%`}</strong><span>答题正确率</span></div>
                <div><strong>{report.reviews}</strong><span>复习次数</span></div>
              </div>
              <div className="ow-review-note"><span className="ow-review-note__line" />{report.suggestions[0] ?? '保持节奏，完成今天的下一项任务。'}</div>
            </>
          ) : <div className="ow-empty-block">完成一些学习活动后，这里会出现你的每日复盘。</div>}
        </section>

        <section className="card ow-home-panel ow-home-panel--focus">
          <div className="ow-panel-heading"><div><span className="ow-eyebrow">FOCUS TIMER</span><h3>专注一小段</h3></div><Clock3 size={16} className="ow-panel-icon" /></div>
          <div className="ow-focus-time">{focus.running ? `${String(Math.floor(focus.seconds / 60)).padStart(2, '0')}:${String(focus.seconds % 60).padStart(2, '0')}` : '25:00'}</div>
          <p>{focus.running ? '专注进行中，完成后会记录到学习统计。' : '用一段不被打断的时间，把今天的任务往前推。'}</p>
          <button className={`btn ${focus.running ? 'btn--danger' : ''}`} onClick={() => focus.running ? endFocus() : setFocus({ running: true, seconds: 0 })}>
            {focus.running ? '停止并记录' : '开始专注'}
          </button>
        </section>

        <section className="card ow-home-panel ow-home-panel--note">
          <div className="ow-panel-heading"><div><span className="ow-eyebrow">QUICK CAPTURE</span><h3>随手记</h3></div><MessageSquare size={16} className="ow-panel-icon" /></div>
          <p>把刚想到的东西先放进知识库，之后再整理。</p>
          <div className="ow-capture-row"><input className="input" value={note} onChange={(event) => setNote(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && saveNote()} placeholder="写下一句话…" /><button className="btn btn--sm" onClick={saveNote} disabled={!note.trim()}>保存</button></div>
          {noteMsg && <span className="ow-capture-status">{noteMsg}</span>}
        </section>

        <section className="card ow-home-panel ow-home-panel--links">
          <div className="ow-panel-heading"><div><span className="ow-eyebrow">SHORTCUTS</span><h3>下一步</h3></div></div>
          <div className="ow-shortcut-list">
            <Link to="/tasks"><span><ListTodo size={14} /> 今日任务</span><ArrowUpRight size={14} /></Link>
            <Link to="/quiz"><span><ListDot /> 开始一次自测</span><ArrowUpRight size={14} /></Link>
            <button onClick={remindMe} type="button"><span><ListDot /> 开启每日提醒</span><ArrowUpRight size={14} /></button>
          </div>
        </section>
      </div>
    </div>
  )
}

function Metric({ label, value, note, icon }: { label: string; value: string; note: string; icon: ReactNode }) {
  return <div className="ow-metric"><span className="ow-metric__icon">{icon}</span><span className="ow-metric__label">{label}</span><strong>{value}</strong><small>{note}</small></div>
}

function ListDot() { return <i className="ow-shortcut-dot" /> }
