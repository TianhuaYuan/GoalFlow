import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { PageHeader } from '../components/layout/PageHeader'

interface RevCard {
  id: number
  topic: string
  question: string
  answer: string
  due_date: string | null
  stability: number
}

const RATING_LABEL: Record<number, string> = { 1: '忘记了', 2: '困难', 3: '记得', 4: '轻松' }

export default function Revision() {
  const [cards, setCards] = useState<RevCard[]>([])
  const [msg, setMsg] = useState('')

  const load = useCallback(async () => {
    try {
      setCards((await api.get<{ cards: RevCard[] }>('/revision/due')).cards)
    } catch { /* noop */ }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const review = async (id: number, rating: number) => {
    try {
      const r = await api.post<{ adaptive: { mastery_after: number } }>(`/revision/${id}/review`, { rating })
      setMsg(`已复习：掌握度 ${Math.round(r.adaptive.mastery_after * 100)}%`)
      load()
    } catch (e) {
      setMsg((e as Error).message)
    }
  }

  return (
    <div className="page product-page product-page--revision">
      <PageHeader eyebrow="SPACED REPETITION" title="复习队列" description="优先处理今天到期的卡片，用回忆质量而不是阅读时长决定下一次复习。" meta={<span className="badge">到期 {cards.length}</span>} />
      {msg && <div className="callout">{msg}</div>}

      {cards.length === 0 && (
        <div className="card">
          <div className="muted">
            没有到期的复习卡片。做错的自测题会自动进入复习队列（FSRS 遗忘曲线调度）。
          </div>
        </div>
      )}

      {cards.map((c) => (
        <div key={c.id} className="card">
          <div className="page__head">
            <span className="badge">{c.topic}</span>
            <span className="muted">稳定性 {c.stability.toFixed(2)}</span>
          </div>
          <p className="q-text">{c.question}</p>
          <details className="muted">
            <summary>查看答案</summary>
            <p>{c.answer}</p>
          </details>
          <div className="action-row" style={{ marginTop: 10 }}>
            {[1, 2, 3, 4].map((r) => (
              <button key={r} className={`btn btn--sm ${r <= 2 ? 'btn--danger' : ''}`} onClick={() => review(c.id, r)}>
                {RATING_LABEL[r]}
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}
