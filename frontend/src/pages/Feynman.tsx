import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Mic, Send, Sparkles, Target, XCircle } from 'lucide-react'
import { api } from '../api'
import { Link } from 'react-router-dom'
import { useSpeechInput } from '../hooks/useSpeechInput'
import { PageHeader } from '../components/layout/PageHeader'
import { ErrorState, Section } from '../components/layout/ProductPrimitives'

interface EvalResult { score: number; feedback: string; score_points: { point: string; quote: string; score: number }[]; gap_types: string[]; adaptive: { skill_status: string; mastery_after: number } }

export default function Feynman() {
  const [topic, setTopic] = useState(''); const [explanation, setExplanation] = useState(''); const [result, setResult] = useState<EvalResult | null>(null); const [message, setMessage] = useState(''); const [busy, setBusy] = useState(false)
  const speech = useSpeechInput(); const previousListening = useRef(speech.listening)
  useEffect(() => { if (previousListening.current && !speech.listening && speech.transcript.trim()) setExplanation((value) => value ? `${value}\n${speech.transcript.trim()}` : speech.transcript.trim()); previousListening.current = speech.listening }, [speech.listening, speech.transcript])
  const evaluate = async () => { if (!topic.trim() || explanation.trim().length < 5) return; setBusy(true); setMessage(''); try { setResult(await api.post<EvalResult>('/feynman/evaluate', { topic: topic.trim(), explanation })) } catch (e) { setMessage((e as Error).message || '评估失败') } finally { setBusy(false) } }
  const score = result ? Math.round(result.score * 100) : 0
  return <div className="page product-page product-page--feynman">
    <PageHeader eyebrow="RETRIEVAL PRACTICE" title="费曼讲回去" description="不看资料解释一个概念。系统会引用你的原话，判断理解是否完整，而不是只看关键词。" />
    <div className="feynman-layout">
      <Section title="开始一次解释" eyebrow="YOUR EXPLANATION" description="选择一个刚学过的知识点，用你自己的语言讲清楚。">
        <div className="feynman-editor">
          <label htmlFor="feynman-topic">知识点</label><input id="feynman-topic" className="input" placeholder="例如：LangGraph 的状态流转" value={topic} onChange={(event) => setTopic(event.target.value)} />
          <div className="feynman-editor__label"><label htmlFor="feynman-answer">你的解释</label><span>{explanation.length} 字</span></div>
          <textarea id="feynman-answer" className="input textarea" rows={10} placeholder="像在给一位聪明但不了解这个概念的同学讲解……" value={explanation} onChange={(event) => setExplanation(event.target.value)} />
          <div className="feynman-editor__foot"><button className={`btn btn--ghost${speech.listening ? ' is-recording' : ''}`} onClick={() => speech.listening ? speech.stop() : speech.start()} disabled={!speech.supported}><Mic size={15} />{speech.listening ? '停止录音' : '语音输入'}</button><span className="muted">至少 5 个字 · 不追求术语堆砌</span><button className="btn" onClick={evaluate} disabled={busy || !topic.trim() || explanation.trim().length < 5}>{busy ? '评估中…' : '提交评估'}<Send size={14} /></button></div>
          {speech.error && <ErrorState message={speech.error} />}{message && <ErrorState message={message} />}
        </div>
      </Section>
      <aside className="feynman-guide"><div className="feynman-guide__title"><Sparkles size={16} />三步检查</div><ol><li><strong>先定义</strong><span>这个概念解决什么问题？</span></li><li><strong>再解释</strong><span>它是怎么工作的？</span></li><li><strong>举例子</strong><span>什么时候会用到它？</span></li></ol></aside>
    </div>
    {result && <Section title="评估结果" eyebrow="EVIDENCE REVIEW" description="结果来自你的解释内容，分数只是入口，重点看具体缺口。"><div className="feynman-result"><div className={`feynman-score ${score >= 80 ? 'feynman-score--good' : 'feynman-score--warn'}`}><strong>{score}</strong><span>/ 100</span><small>理解得分</small></div><div className="feynman-result__summary"><h3>{result.feedback}</h3><p><Target size={14} />掌握度：{result.adaptive.skill_status} · {Math.round(result.adaptive.mastery_after * 100)}%</p><div className="action-row"><Link className="btn btn--ghost btn--sm" to="/materials">补一份资料</Link><Link className="btn btn--ghost btn--sm" to="/quiz">用题目验证</Link></div></div></div><div className="evidence-list">{result.score_points.map((point, index) => <div className="evidence-item" key={`${point.point}-${index}`}>{point.score > 0 ? <CheckCircle2 size={17} /> : <XCircle size={17} />}<div><strong>{point.point}</strong>{point.quote && <p>“{point.quote}”</p>}</div></div>)}</div>{result.gap_types.length > 0 && <div className="feynman-gaps"><strong>待补缺口</strong>{result.gap_types.map((gap) => <span className="badge badge--warn" key={gap}>{gap}</span>)}</div>}</Section>}
  </div>
}
