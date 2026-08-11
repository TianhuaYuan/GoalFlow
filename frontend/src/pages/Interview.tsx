import { useState } from 'react'
import { CheckCircle2, Mic2, Send, StopCircle } from 'lucide-react'
import { api } from '../api'
import { PageHeader } from '../components/layout/PageHeader'
import { EmptyState, ErrorState, MetricStrip, Section } from '../components/layout/ProductPrimitives'

interface InterviewSession { id: number; subject: string; status: string; difficulty: number }
interface InterviewTurn { id: number; sequence: number; question: string; answer?: string | null; evaluation?: { score?: number; feedback?: string; strengths?: string[]; gaps?: string[] } }

export default function Interview() {
  const [subject, setSubject] = useState('Python AI Agent 开发')
  const [difficulty, setDifficulty] = useState(2)
  const [session, setSession] = useState<InterviewSession | null>(null)
  const [turn, setTurn] = useState<InterviewTurn | null>(null)
  const [answer, setAnswer] = useState('')
  const [history, setHistory] = useState<InterviewTurn[]>([])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  const start = async () => {
    if (!subject.trim()) return
    setBusy(true); setMessage('')
    try {
      const response = await api.post<{ session: InterviewSession }>('/interviews/sessions', { subject: subject.trim(), difficulty })
      const next = await api.get<{ turn: InterviewTurn }>(`/interviews/${response.session.id}/next`)
      setSession(response.session); setTurn(next.turn); setHistory([]); setAnswer('')
    } catch (error) { setMessage((error as Error).message || '无法开始面试') }
    finally { setBusy(false) }
  }

  const submit = async () => {
    if (!session || !turn || !answer.trim()) return
    setBusy(true); setMessage('')
    try {
      const response = await api.post<{ turn_id: number; evaluation?: InterviewTurn['evaluation'] }>(`/interviews/${session.id}/turns`, { turn_id: turn.id, answer })
      setHistory((items) => [...items, { ...turn, answer, evaluation: response.evaluation }])
      const next = await api.get<{ turn: InterviewTurn }>(`/interviews/${session.id}/next`)
      setTurn(next.turn); setAnswer('')
    } catch (error) { setMessage((error as Error).message || '提交回答失败') }
    finally { setBusy(false) }
  }

  return <div className="page product-page product-page--interview">
    <PageHeader eyebrow="INTERVIEW PRACTICE" title="模拟面试" description="按真实面试节奏回答一个问题，再根据回答中的证据给出追问和改进方向。" meta={<span className="badge"><Mic2 size={12} /> {session ? '进行中' : '未开始'}</span>} />
    <MetricStrip items={[{ label: '面试主题', value: session?.subject ?? '待选择', detail: '从一个岗位方向开始' }, { label: '当前难度', value: `${difficulty}/3`, detail: '可在开始前调整' }, { label: '已回答', value: history.length, detail: '每次回答都会留痕' }, { label: '反馈方式', value: 'Evidence', detail: '基于回答内容' }]} />
    {!session && <Section title="准备一次面试" eyebrow="SETUP" description="先确定练习方向和难度，开始后会进入连续问答。"><div className="interview-setup"><label htmlFor="interview-subject">练习方向</label><input id="interview-subject" className="input" value={subject} onChange={(event) => setSubject(event.target.value)} placeholder="例如：后端开发 / AI Agent" /><label htmlFor="interview-difficulty">难度</label><select id="interview-difficulty" className="select" value={difficulty} onChange={(event) => setDifficulty(Number(event.target.value))}><option value={1}>1 · 基础</option><option value={2}>2 · 常规</option><option value={3}>3 · 深挖</option></select><button className="btn" onClick={start} disabled={busy || !subject.trim()}>{busy ? '准备中…' : '开始面试'}<Mic2 size={14} /></button></div>{message && <ErrorState message={message} />}</Section>}
    {session && turn ? <Section title={`第 ${turn.sequence + 1} 题`} eyebrow={session.subject.toUpperCase()} description="先说结论，再补充你做过什么、为什么这样做，以及如何验证。"><article className="interview-question"><h2>{turn.question}</h2><textarea className="input textarea" rows={8} aria-label="面试回答" value={answer} onChange={(event) => setAnswer(event.target.value)} placeholder="像在真实面试中一样回答，尽量给出具体背景、行动和结果……" /><div className="interview-question__foot"><span className="muted">{answer.length} 个字符 · 评估会关注具体证据</span><button className="btn" onClick={submit} disabled={busy || !answer.trim()}>{busy ? '评估中…' : '提交回答'}<Send size={14} /></button></div></article></Section> : session && <EmptyState title="这一轮已完成" description="你可以回看下面的回答记录，或重新开始一轮面试。" icon={<CheckCircle2 size={18} />} action={<button className="btn btn--ghost" onClick={() => setSession(null)}>开始新一轮</button>} />}
    {history.length > 0 && <Section title="回答记录" eyebrow="REVIEW"><div className="interview-history">{history.map((item) => <article className="interview-history__item" key={item.id}><div><span className="ow-eyebrow">QUESTION {item.sequence + 1}</span><h3>{item.question}</h3><p>{item.answer}</p></div>{item.evaluation && <div className="interview-feedback"><strong>{Math.round((item.evaluation.score ?? 0) * 100)} 分</strong><span>{item.evaluation.feedback ?? '已完成评估'}</span></div>}</article>)}</div></Section>}
    {message && session && <ErrorState message={message} />}
    {session && <button className="btn btn--danger" onClick={() => { setSession(null); setTurn(null); setHistory([]); setAnswer('') }}><StopCircle size={14} />结束本轮</button>}
  </div>
}
