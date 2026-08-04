import { useState } from 'react'
import { api } from '../api'

interface EvalResult {
  score: number
  feedback: string
  score_points: { point: string; quote: string; score: number }[]
  gap_types: string[]
  adaptive: { skill_status: string; mastery_after: number }
}

export default function Feynman() {
  const [topic, setTopic] = useState('')
  const [explanation, setExplanation] = useState('')
  const [result, setResult] = useState<EvalResult | null>(null)
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  const evaluate = async () => {
    if (!topic.trim() || explanation.trim().length < 5) return
    setBusy(true)
    setMsg('')
    try {
      setResult(await api.post<EvalResult>('/feynman/evaluate', { topic: topic.trim(), explanation }))
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="page">
      <h2 className="page__title">费曼讲回去</h2>
      <div className="muted">
        把刚学的概念讲给 AI 听。评估会检查你是否真正理解（证据化评分：每点带你的原话引用），
        并标注暴露的认知缺口。
      </div>

      <div className="card">
        <input
          className="input"
          style={{ width: '100%', marginBottom: 8 }}
          placeholder="概念主题，如：异步编程"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
        />
        <textarea
          className="input textarea"
          rows={6}
          placeholder="用你自己的话讲解这个概念…（不用追求术语，讲清楚就行）"
          value={explanation}
          onChange={(e) => setExplanation(e.target.value)}
        />
        <button className="btn" onClick={evaluate} disabled={busy}>
          {busy ? '评估中…' : '讲回去，接受评估'}
        </button>
        {msg && <div className="error-text">{msg}</div>}
      </div>

      {result && (
        <div className={`card result ${result.score >= 0.8 ? 'result--pass' : 'result--fail'}`}>
          <div className="result__head">
            <strong>理解度：{Math.round(result.score * 100)} 分</strong>
            <span className="muted">掌握度 {result.adaptive.skill_status}（{Math.round(result.adaptive.mastery_after * 100)}%）</span>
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
          {result.gap_types.length > 0 && (
            <div className="result__adaptive">暴露的缺口：{result.gap_types.join('、')}</div>
          )}
        </div>
      )}
    </div>
  )
}
