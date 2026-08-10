import { useCallback, useEffect, useState } from 'react'
import { Brain, Check, Clock3, RotateCcw } from 'lucide-react'
import { api } from '../api'
import { PageHeader } from '../components/layout/PageHeader'
import { EmptyState, ErrorState, LoadingState, MetricStrip, Section } from '../components/layout/ProductPrimitives'

interface RevCard { id: number; topic: string; question: string; answer: string; due_date: string | null; stability: number }
const RATINGS = [{ value: 1, label: '完全忘记', hint: '重新安排' }, { value: 2, label: '很困难', hint: '尽快再见' }, { value: 3, label: '想起来了', hint: '正常间隔' }, { value: 4, label: '很轻松', hint: '拉长间隔' }]

export default function Revision() {
  const [cards, setCards] = useState<RevCard[]>([])
  const [revealed, setRevealed] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState<number | null>(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const load = useCallback(async () => { setLoading(true); setError(''); try { setCards((await api.get<{ cards: RevCard[] }>('/revision/due')).cards) } catch (e) { setError((e as Error).message || '复习队列加载失败') } finally { setLoading(false) } }, [])
  useEffect(() => { load() }, [load])
  const review = async (id: number, rating: number) => { setBusy(id); try { const result = await api.post<{ card: RevCard; adaptive: { mastery_after: number } }>(`/revision/${id}/review`, { rating }); setMessage(`已记录。当前掌握度 ${Math.round(result.adaptive.mastery_after * 100)}%，下一次复习：${result.card.due_date ?? '稍后计算'}`); setRevealed(null); await load() } catch (e) { setError((e as Error).message) } finally { setBusy(null) } }

  return <div className="page product-page product-page--revision">
    <PageHeader eyebrow="SPACED REPETITION" title="复习队列" description="先凭记忆回答，再揭示答案。你的评分会决定下一次出现的时间。" meta={<span className="badge"><Clock3 size={12} /> {cards.length} 张到期</span>} />
    {!loading && !error && <MetricStrip items={[{ label: '今日到期', value: cards.length, detail: '按优先级排列' }, { label: '复习原则', value: 'Recall', detail: '先回忆后查看' }, { label: '评分等级', value: '1—4', detail: '困难到轻松' }, { label: '队列状态', value: cards.length ? 'Ready' : 'Clear', detail: cards.length ? '可以开始' : '暂时清空' }]} />}
    {message && <div className="product-success"><Check size={15} />{message}</div>}
    {error && <ErrorState message={error} onRetry={load} />}
    <Section title="现在复习" eyebrow="DUE NOW" description="不要连续跳过困难卡片；困难正是记忆需要被强化的地方。">
      {loading ? <LoadingState label="正在整理复习队列" /> : cards.length === 0 ? <EmptyState title="复习队列已清空" description="今天没有到期卡片。去做一次自测，新的薄弱知识点会自动进入队列。" icon={<Brain size={18} />} /> : <div className="revision-stack">{cards.map((card, index) => <article className={`revision-card${revealed === card.id ? ' revision-card--revealed' : ''}`} key={card.id}>
        <div className="revision-card__top"><span className="revision-card__index">{String(index + 1).padStart(2, '0')}</span><span className="badge">{card.topic}</span><span className="revision-card__stability">稳定性 {card.stability.toFixed(1)}</span></div>
        <div className="revision-card__question"><span className="ow-eyebrow">QUESTION</span><h3>{card.question}</h3></div>
        {revealed === card.id ? <div className="revision-card__answer"><span className="ow-eyebrow">REFERENCE ANSWER</span><p>{card.answer}</p></div> : <button className="revision-reveal" onClick={() => setRevealed(card.id)}><RotateCcw size={15} />我已经想好了，查看答案</button>}
        {revealed === card.id && <div className="revision-rating"><span>这次回忆有多轻松？</span><div>{RATINGS.map((rating) => <button className={`revision-rating__button revision-rating__button--${rating.value}`} key={rating.value} disabled={busy === card.id} onClick={() => review(card.id, rating.value)}><strong>{rating.value}</strong><span>{rating.label}</span><small>{rating.hint}</small></button>)}</div></div>}
      </article>)}</div>}
    </Section>
  </div>
}
