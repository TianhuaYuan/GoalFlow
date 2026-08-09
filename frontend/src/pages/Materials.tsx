import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { PageHeader } from '../components/layout/PageHeader'

interface Material {
  id: number
  title: string
  source: string
  source_url: string
  topic: string
  favorite: boolean
  created_at: string | null
}

interface SearchResult {
  id: string
  content: string
  title: string
  topic: string
  score: number
}

export default function Materials() {
  const [materials, setMaterials] = useState<Material[]>([])
  const [favoriteOnly, setFavoriteOnly] = useState(false)
  const [topic, setTopic] = useState('')
  const [importForm, setImportForm] = useState({ title: '', content: '', topic: '' })
  const [searchQ, setSearchQ] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const uploadFile = async (file: File) => {
    setBusy(true)
    setMsg('')
    try {
      const fd = new FormData()
      fd.append('file', file)
      if (importForm.topic) fd.append('topic', importForm.topic)
      const resp = await fetch('/api/materials/upload', { method: 'POST', body: fd })
      const r = await resp.json()
      if (!resp.ok) throw new Error(r.message || '上传失败')
      setMsg(r.deduplicated ? `已导入《${r.material.title}》（去重）` : `已导入《${r.material.title}》（${r.chars} 字）`)
      load()
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const load = useCallback(async () => {
    try {
      const url = favoriteOnly ? '/materials?favorite_only=true' : '/materials'
      setMaterials((await api.get<{ materials: Material[] }>(url)).materials)
    } catch { /* noop */ }
  }, [favoriteOnly])

  useEffect(() => {
    load()
  }, [load])

  const generate = async () => {
    if (!topic.trim()) return
    setBusy(true)
    setMsg('')
    try {
      const r = await api.post<{ material: Material; sources: unknown[] }>('/materials/generate', {
        topic: topic.trim(),
      })
      setMsg(`已生成《${r.material.title}》`)
      setTopic('')
      load()
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const importMaterial = async () => {
    if (!importForm.title.trim() || importForm.content.trim().length < 10) return
    setBusy(true)
    try {
      const r = await api.post<{ material: Material; deduplicated: boolean }>('/materials/import', importForm)
      setMsg(r.deduplicated ? '内容已存在（去重）' : `已导入《${r.material.title}》`)
      setImportForm({ title: '', content: '', topic: '' })
      load()
    } catch (e) {
      setMsg((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const search = async () => {
    if (!searchQ.trim()) return
    try {
      const r = await api.get<{ results: SearchResult[] }>(`/materials/search?q=${encodeURIComponent(searchQ)}`)
      setResults(r.results)
    } catch (e) {
      setMsg((e as Error).message)
    }
  }

  const markWrong = async (id: number) => {
    await api.post(`/materials/${id}/feedback`, { correct: false })
    setMsg('已标记内容有误并从检索中移除')
    load()
  }

  const toggleFavorite = async (m: Material) => {
    const next = !m.favorite
    setMaterials((prev) => prev.map((x) => (x.id === m.id ? { ...x, favorite: next } : x))) // 乐观更新
    try {
      await api.post(`/materials/${m.id}/favorite`, { favorite: next })
      load() // 以服务端为准刷新（只看收藏模式下去星自动移出列表）
    } catch (e) {
      setMaterials((prev) => prev.map((x) => (x.id === m.id ? { ...x, favorite: m.favorite } : x)))
      setMsg((e as Error).message)
    }
  }

  return (
    <div className="page product-page product-page--materials">
      <PageHeader eyebrow="PERSONAL KNOWLEDGE" title="知识库" description="把资料、AI 生成内容和检索结果放到同一个可追溯的学习上下文里。" />
      {msg && <div className="callout">{msg}</div>}

      <div className="card">
        <h3>AI 生成资料（可溯源）</h3>
        <div className="row">
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="知识点，如：LangGraph 状态机"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
          />
          <button className="btn" onClick={generate} disabled={busy || !topic.trim()}>
            生成
          </button>
        </div>
      </div>

      <div className="card">
        <h3>导入资料</h3>
        <div className="row" style={{ marginBottom: 8 }}>
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.txt,.md"
            style={{ display: 'none' }}
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) uploadFile(f)
              e.target.value = ''
            }}
          />
          <button className="btn btn--ghost" onClick={() => fileRef.current?.click()} disabled={busy}>
            {busy ? '解析中…' : '📄 上传文件（PDF/TXT/MD）'}
          </button>
        </div>
        <input
          className="input"
          placeholder="标题"
          value={importForm.title}
          onChange={(e) => setImportForm({ ...importForm, title: e.target.value })}
        />
        <input
          className="input"
          placeholder="归属知识点（可选）"
          value={importForm.topic}
          onChange={(e) => setImportForm({ ...importForm, topic: e.target.value })}
        />
        <textarea
          className="input textarea"
          rows={4}
          placeholder="粘贴学习笔记/文档正文（≥10 字）…"
          value={importForm.content}
          onChange={(e) => setImportForm({ ...importForm, content: e.target.value })}
        />
        <button className="btn" onClick={importMaterial} disabled={busy}>
          导入
        </button>
      </div>

      <div className="card">
        <h3>知识库检索</h3>
        <div className="row">
          <input
            className="input"
            style={{ flex: 1 }}
            placeholder="语义检索，如：异步和并发的区别"
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && search()}
          />
          <button className="btn" onClick={search}>
            检索
          </button>
        </div>
        {results.length > 0 && (
          <ul className="list" style={{ marginTop: 12 }}>
            {results.map((r) => (
              <li key={r.id} className="list-item list-item--static">
                <strong>{r.title}</strong>
                <div className="muted">{r.content}</div>
                <div className="muted">
                  {r.topic} · 相关度 {Math.round(r.score * 100)}%
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="card">
        <div className="page__head">
          <h3>资料库（{materials.length}）</h3>
          <button
            className={`chip ${favoriteOnly ? 'chip--active' : ''}`}
            onClick={() => setFavoriteOnly((v) => !v)}
            title="只看收藏"
          >
            {favoriteOnly ? '★ 只看收藏' : '☆ 只看收藏'}
          </button>
        </div>
        <div className="list">
          {materials.map((m) => (
            <div key={m.id} className="list-item list-item--static">
              <div>
                <strong>{m.title}</strong>
                <span className="badge">{m.source === 'generated' ? 'AI 生成' : '导入'}</span>
                {m.source_url && <div className="muted">来源：{m.source_url}</div>}
              </div>
              <div className="row">
                <button
                  className={`btn btn--sm ${m.favorite ? '' : 'btn--ghost'}`}
                  onClick={() => toggleFavorite(m)}
                  title={m.favorite ? '取消收藏' : '收藏'}
                >
                  {m.favorite ? '★' : '☆'}
                </button>
                <button className="btn btn--sm btn--danger" onClick={() => markWrong(m.id)}>
                  内容有误
                </button>
              </div>
            </div>
          ))}
          {materials.length === 0 && <div className="muted">还没有资料。生成或导入后会自动索引，供问答与检索使用。</div>}
        </div>
      </div>
    </div>
  )
}
