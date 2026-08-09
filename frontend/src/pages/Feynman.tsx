import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useSpeechInput } from '../hooks/useSpeechInput'
import { PageHeader } from '../components/layout/PageHeader'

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
  const speech = useSpeechInput()
  const prevListeningRef = useRef(speech.listening)

  // 录音结束（listening true→false）时把已识别文本追加到 explanation
  useEffect(() => {
    if (prevListeningRef.current && !speech.listening) {
      const t = speech.transcript.trim()
      if (t) setExplanation((prev) => (prev ? `${prev}\n${t}` : t))
    }
    prevListeningRef.current = speech.listening
  }, [speech.listening, speech.transcript])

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
    <div className="page product-page product-page--feynman">
      <PageHeader eyebrow="RETRIEVAL PRACTICE" title="费曼讲回去" description="用自己的话解释一个概念，系统按证据评分并标记真正的理解缺口。" />

      <div className="card">
        <input
          className="input"
          style={{ width: '100%', marginBottom: 8 }}
          placeholder="概念主题，如：异步编程"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
        />
        <div className="row" style={{ marginBottom: 8 }}>
          <button
            className="btn btn--ghost"
            style={
              speech.listening
                ? {
                    borderColor: 'var(--danger)',
                    color: 'var(--danger)',
                    background: 'rgba(248, 113, 113, 0.1)',
                    animation: 'thinkPulse 1s ease-in-out infinite',
                  }
                : undefined
            }
            onClick={() => (speech.listening ? speech.stop() : speech.start())}
            disabled={!speech.supported}
            title={
              !speech.supported
                ? '当前浏览器不支持语音输入，请使用 Chrome / Edge'
                : speech.listening
                  ? '点击停止录音'
                  : '点击开始语音输入（zh-CN）'
            }
          >
            {speech.listening ? '⏹ 录音中…' : '🎤 语音输入'}
          </button>
          {speech.error && <span className="error-text">{speech.error}</span>}
        </div>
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
