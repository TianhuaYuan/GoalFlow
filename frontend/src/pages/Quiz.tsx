import { useEffect, useState } from 'react'
import { api } from '../api'
import { PageHeader } from '../components/layout/PageHeader'

interface Question {
  id: number
  topic: string
  question: string
  options: string[] | null
  difficulty: number
  answer?: string
  explanation?: string
}

interface GradeResult {
  score: number
  feedback: string
  evaluated_by: string
  score_points: { point: string; quote: string; score: number; max: number }[]
  correct_answer: string
  adaptive: { skill_status: string; mastery_after: number; strengthened_task_ids: number[] }
}

interface WrongItem {
  question: Question
  attempt: { id: number; user_answer: string; score: number; feedback: string }
}

export default function Quiz() {
  const [topic, setTopic] = useState('')
  const [count, setCount] = useState(3)
  const [questions, setQuestions] = useState<Question[]>([])
  const [current, setCurrent] = useState(0)
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState<GradeResult | null>(null)
  const [wrongBank, setWrongBank] = useState<WrongItem[]>([])
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  const loadWrong = () => {
    api.get<{ items: WrongItem[] }>('/quiz/wrong-bank').then((r) => setWrongBank(r.items)).catch(() => {})
  }

  useEffect(loadWrong, [])

  const generate = async () => {
    if (!topic.trim()) return
    setBusy(true)
    setMsg('')
    try {
      const r = await api.post<{ questions: Question[] }>('/quiz/generate', { topic: topic.trim(), count })
      setQuestions(r.questions)
      setCurrent(0)
      setResult(null)
      setAnswer('')
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const submit = async () => {
    if (!answer.trim()) return
    setBusy(true)
    try {
      const q = questions[current]
      setResult(await api.post<GradeResult>('/quiz/attempts', { question_id: q.id, user_answer: answer }))
      loadWrong()
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const next = () => {
    setResult(null)
    setAnswer('')
    setCurrent((i) => i + 1)
  }

  const q = questions[current]

  return (
    <div className="page product-page product-page--quiz">
      <PageHeader eyebrow="ACTIVE RECALL" title="自测判卷" description="按知识点生成题目，提交后获得证据化反馈，并自动沉淀到错题复习队列。" />

      <div className="card">
        <h3>出题</h3>
        <div className="row">
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="知识点，如：FastAPI / LangGraph"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
          />
          <select className="select" value={count} onChange={(e) => setCount(Number(e.target.value))}>
            {[1, 2, 3, 5].map((n) => (
              <option key={n} value={n}>{n} 题</option>
            ))}
          </select>
          <button className="btn" onClick={generate} disabled={busy || !topic.trim()}>
            生成
          </button>
        </div>
        {msg && <div className="error-text">{msg}</div>}
      </div>

      {q && (
        <div className="card">
          <div className="page__head">
            <h3>
              第 {current + 1}/{questions.length} 题
            </h3>
            <span className="badge">{q.topic}</span>
          </div>
          <p className="q-text">{q.question}</p>

          {q.options ? (
            <div className="options">
              {q.options.map((opt) => (
                <button
                  key={opt}
                  className={`option${answer === opt[0] ? ' option--selected' : ''}`}
                  onClick={() => {
                    setAnswer(opt[0])
                    setResult(null)
                  }}
                >
                  {opt}
                </button>
              ))}
            </div>
          ) : (
            <textarea
              className="input textarea"
              placeholder="写下你的答案…"
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              rows={4}
            />
          )}

          <div className="action-row">
            <button className="btn" onClick={submit} disabled={busy || !answer.trim()}>
              提交判卷
            </button>
            {result && current < questions.length - 1 && (
              <button className="btn btn--ghost" onClick={next}>
                下一题
              </button>
            )}
          </div>

          {result && (
            <div className={`result ${result.score >= 0.8 ? 'result--pass' : 'result--fail'}`}>
              <div className="result__head">
                <strong>得分：{Math.round(result.score * 100)} 分</strong>
                <span className="muted">判卷方式：{result.evaluated_by === 'llm' ? 'LLM 证据化评分' : '规则比对'}</span>
              </div>
              <p>{result.feedback}</p>
              {result.score_points.length > 0 && (
                <ul className="points">
                  {result.score_points.map((p, i) => (
                    <li key={i} className="point">
                      <span className={`point__mark ${p.score > 0 ? 'point__mark--ok' : 'point__mark--no'}`}>
                        {p.score > 0 ? '✓' : '✗'}
                      </span>
                      <span>
                        <strong>{p.point}</strong>
                        {p.quote && <div className="muted">引用：「{p.quote}」</div>}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              <div className="result__adaptive">
                掌握度：{result.adaptive.skill_status}（{Math.round(result.adaptive.mastery_after * 100)}%）
                {result.adaptive.strengthened_task_ids.length > 0 && ' · 相关任务已加密'}
              </div>
            </div>
          )}
        </div>
      )}

      {wrongBank.length > 0 && (
        <div className="card">
          <h3>错题本（{wrongBank.length}）</h3>
          <div className="list">
            {wrongBank.map((w) => (
              <div key={w.question.id} className="list-item list-item--static">
                <div>
                  <strong>{w.question.question}</strong>
                  <div className="muted">
                    你的答案：{w.attempt.user_answer} · 得分 {Math.round(w.attempt.score * 100)}
                  </div>
                  {w.attempt.feedback && <div className="muted">{w.attempt.feedback}</div>}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
