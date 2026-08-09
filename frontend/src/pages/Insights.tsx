import { useCallback, useEffect, useMemo, useState } from 'react'
import { PolarAngleAxis, PolarGrid, Radar, RadarChart, ResponsiveContainer } from 'recharts'
import { api } from '../api'
import { useCssVar } from '../theme/useCssVar'
import { PageHeader } from '../components/layout/PageHeader'

interface Blindspot {
  id: number
  title: string
  pattern_type: string
  description: string
  evidence: { attempt_id: number; topic: string; question: string; reason: string }[]
  severity: number
  status: string
}

interface Mastery {
  id: number
  name: string
  current_mastery: number
  status: string
  adjust_reason: string
}

const SEVERITY_LABEL: Record<number, string> = { 1: '轻', 2: '中', 3: '重' }

interface Probe {
  question: string
  answer: string
  result?: { score: number; feedback: string }
}

export default function Insights() {
  const [profiles, setProfiles] = useState<Blindspot[]>([])
  const [mastery, setMastery] = useState<Mastery[]>([])
  const [analyzing, setAnalyzing] = useState(false)
  const [msg, setMsg] = useState('')
  const [probes, setProbes] = useState<Record<number, Probe>>({})
  const [progress, setProgress] = useState<Record<number, number[]>>({})

  // recharts 的 stroke/fill 属性不解析 CSS var()，故运行时读取主题主色
  const primary = useCssVar('--primary')

  const loadProgress = async (id: number) => {
    try {
      const r = await api.get<{ points: { score: number }[] }>(`/blindspots/${id}/progress`)
      setProgress((pp) => ({ ...pp, [id]: r.points.map((x) => x.score) }))
    } catch { /* noop */ }
  }

  const runProbe = async (id: number) => {
    try {
      const r = await api.post<{ question: string }>(`/blindspots/${id}/probe`)
      setProbes((p) => ({ ...p, [id]: { question: r.question, answer: '' } }))
      loadProgress(id)
    } catch (e) {
      setMsg((e as Error).message)
    }
  }

  const submitProbe = async (id: number) => {
    const probe = probes[id]
    if (!probe || !probe.answer.trim()) return
    try {
      const r = await api.post<{ score: number; feedback: string }>(`/blindspots/${id}/answer`, {
        question: probe.question,
        user_answer: probe.answer,
      })
      setProbes((p) => ({ ...p, [id]: { ...probe, result: r } }))
      loadProgress(id)
    } catch (e) {
      setMsg((e as Error).message)
    }
  }

  const load = useCallback(async () => {
    try {
      setProfiles((await api.get<{ profiles: Blindspot[] }>('/blindspots')).profiles)
      setMastery((await api.get<{ topics: Mastery[] }>('/mastery')).topics)
    } catch { /* noop */ }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const analyze = async () => {
    setAnalyzing(true)
    setMsg('')
    try {
      const r = await api.post<{ count: number; used_llm: boolean }>('/blindspots/analyze')
      setMsg(`分析完成，识别出 ${r.count} 个盲区模式${r.used_llm ? '（LLM 辅助）' : ''}`)
      load()
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setAnalyzing(false)
    }
  }

  const radarData = useMemo(
    () => mastery.map((m) => ({ topic: m.name, mastery: Math.round(m.current_mastery * 100) })),
    [mastery],
  )

  return (
    <div className="page product-page product-page--insights">
      <PageHeader eyebrow="MRI / BLINDSPOTS" title="认知模式洞察" description="从答题证据中找出反复出现的错误模式，再用迁移探针验证它是否真的被修复。" actions={<button className="btn" onClick={analyze} disabled={analyzing}>
          {analyzing ? '分析中…' : '运行 MRI 分析'}
        </button>} />
      {msg && <div className="callout">{msg}</div>}

      {radarData.length >= 3 && (
        <div className="card" style={{ height: 300 }}>
          <h3>掌握度雷达</h3>
          <ResponsiveContainer width="100%" height="100%">
            <RadarChart data={radarData} outerRadius="70%">
              <PolarGrid />
              <PolarAngleAxis dataKey="topic" tick={{ fontSize: 12 }} />
              <Radar dataKey="mastery" stroke={primary} fill={primary} fillOpacity={0.25} />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      )}

      {profiles.length === 0 && (
        <div className="card">
          <div className="muted">
            还没有盲区画像。多做一些自测（故意做错的题也会被记录），然后点击"运行 MRI 分析"，
            系统会跨概念聚类你的系统性错误（如"总忽略边界条件"）。
          </div>
        </div>
      )}

      {profiles.map((p) => (
        <div key={p.id} className="card">
          <div className="page__head">
            <h3>{p.title}</h3>
            <span className="badge">严重度 {SEVERITY_LABEL[p.severity]}</span>
            <span className={`badge ${p.status === 'confirmed' ? 'badge--warn' : ''}`}>{p.status}</span>
          </div>
          <p className="muted">{p.description}</p>
          {p.evidence.length > 0 && (
            <div className="list">
              {p.evidence.map((e) => (
                <div key={e.attempt_id} className="list-item list-item--static">
                  <div>
                    <span className="badge">{e.topic}</span>
                    <div>{e.question}</div>
                    {e.reason && <div className="muted">归因：{e.reason}</div>}
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* 迁移探针：同一盲区换新场景复测 */}
          <div className="action-row" style={{ marginTop: 12 }}>
            <button className="btn btn--sm btn--ghost" onClick={() => runProbe(p.id)}>
              迁移复测
            </button>
            {progress[p.id] && progress[p.id].length > 0 && (
              <span className="muted">
                迁移得分曲线：{progress[p.id].map((s) => `${s}%`).join(' → ')}
              </span>
            )}
          </div>
          {probes[p.id] && (
            <div className="result" style={{ marginTop: 10 }}>
              <p className="q-text">{probes[p.id].question}</p>
              <textarea
                className="input textarea"
                rows={3}
                placeholder="作答：你会怎么处理这个新场景？"
                value={probes[p.id].answer}
                onChange={(e) =>
                  setProbes((pp) => ({ ...pp, [p.id]: { ...probes[p.id], answer: e.target.value } }))
                }
              />
              <div className="action-row">
                <button className="btn btn--sm" onClick={() => submitProbe(p.id)} disabled={!probes[p.id].answer.trim()}>
                  提交判卷
                </button>
                {probes[p.id].result && (
                  <span className={`${probes[p.id].result!.score >= 0.8 ? '' : 'muted'}`}>
                    迁移得分：{Math.round(probes[p.id].result!.score * 100)} 分 · {probes[p.id].result!.feedback}
                  </span>
                )}
              </div>
            </div>
          )}
        </div>
      ))}

      <div className="card">
        <h3>掌握度</h3>
        {mastery.length === 0 && <div className="muted">答题后才会生成掌握度。</div>}
        <div className="list">
          {mastery.map((m) => (
            <div key={m.id} className="list-item list-item--static">
              <div>
                <strong>{m.name}</strong>
                <span className={`badge ${m.status === 'weak' ? 'badge--warn' : ''}`}>{m.status}</span>
              </div>
              <div className="progress" style={{ width: 180 }}>
                <div className="progress__bar">
                  <div
                    className="progress__fill"
                    style={{ width: `${Math.round(m.current_mastery * 100)}%` }}
                  />
                </div>
                <span className="muted">{Math.round(m.current_mastery * 100)}%</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
