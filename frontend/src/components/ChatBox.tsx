import { useEffect, useRef, useState } from 'react'
import { api } from '../api'

interface Conv {
  id: number
  title: string
  updated_at: string | null
}
interface Msg {
  id: number
  role: string
  content: string
}

/** 全局对话浮动框（有上下文问答）—— 右下角唤起，SSE 流式渲染。 */
export default function ChatBox() {
  const [open, setOpen] = useState(false)
  const [convs, setConvs] = useState<Conv[]>([])
  const [convId, setConvId] = useState<number | null>(null)
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [draft, setDraft] = useState('')
  const [loading, setLoading] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  const stopGenerate = () => {
    abortRef.current?.abort()
  }

  const loadConvs = async (pickId?: number) => {
    try {
      const r = await api.get<{ conversations: Conv[] }>('/conversations')
      setConvs(r.conversations)
      const target = pickId ?? (r.conversations.length ? r.conversations[0].id : null)
      if (target) await selectConv(target)
    } catch {
      /* 后端未起 */
    }
  }

  const selectConv = async (id: number) => {
    setConvId(id)
    setLoading(true)
    try {
      const r = await api.get<{ messages: Msg[] }>(`/conversations/${id}`)
      setMessages(r.messages)
    } catch {
      /* noop */
    } finally {
      setLoading(false)
    }
    setDraft('')
  }

  const newConv = async () => {
    try {
      const r = await api.post<{ conversation: Conv }>('/conversations', {})
      await loadConvs(r.conversation.id)
    } catch {
      /* noop */
    }
  }

  const send = async () => {
    const text = input.trim()
    if (!text || !convId || streaming) return
    setMessages((m) => [...m, { id: -Date.now(), role: 'user', content: text }])
    setInput('')
    setStreaming(true)
    setDraft('')
    let assistantId = -1
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const resp = await fetch(`/api/conversations/${convId}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: text }),
        signal: controller.signal,
      })
      const reader = resp.body!.getReader()
      const decoder = new TextDecoder()
      let buf = ''
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        buf += decoder.decode(value, { stream: true })
        const lines = buf.split('\n')
        buf = lines.pop() ?? ''
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          let evt: Record<string, unknown>
          try {
            evt = JSON.parse(line.slice(6))
          } catch {
            continue
          }
          if (evt.type === 'token') setDraft((d) => d + String(evt.delta ?? ''))
          else if (evt.type === 'done') {
            assistantId = Number(evt.message_id)
            setMessages((m) => [
              ...m,
              { id: assistantId, role: 'assistant', content: String(evt.content ?? '') },
            ])
            setDraft('')
          } else if (evt.type === 'error') {
            setMessages((m) => [
              ...m,
              { id: -Date.now(), role: 'assistant', content: `⚠️ ${String(evt.message ?? '生成失败')}` },
            ])
            setDraft('')
          }
        }
      }
    } catch (err) {
      const aborted = (err as Error).name === 'AbortError'
      setMessages((m) => [
        ...m,
        {
          id: -Date.now(),
          role: 'assistant',
          content: aborted
            ? (draft ? draft + '\n\n⏹ 已停止生成' : '⏹ 已停止生成')
            : '⚠️ 网络错误，请确认后端已启动',
        },
      ])
      if (aborted) setDraft('')
    }
    setStreaming(false)
    abortRef.current = null
    loadConvs(convId)
  }

  useEffect(() => {
    if (open) loadConvs()
  }, [open])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, draft, open])

  return (
    <>
      {/* 浮动按钮 */}
      <button className="chat-fab" onClick={() => setOpen((o) => !o)} aria-label="有上下文问答">
        {open ? '✕' : '💬'}
      </button>

      {open && (
        <div className="chat-panel">
          <div className="chat-panel__head">
            <span>
              <strong>有上下文问答</strong>
              <span className="muted"> 自动注入画像/薄弱点/知识库</span>
            </span>
            <div className="row">
              <button className="btn btn--sm btn--ghost" onClick={newConv}>
                新对话
              </button>
            </div>
          </div>

          <div className="chat-panel__convs">
            {convs.slice(0, 8).map((c) => (
              <button
                key={c.id}
                className={`chip ${c.id === convId ? 'chip--active' : ''}`}
                onClick={() => selectConv(c.id)}
              >
                {c.title}
              </button>
            ))}
          </div>

          <div className="chat-panel__body">
            {loading && <div className="muted">加载中…</div>}
            {!loading && messages.length === 0 && (
              <div className="muted chat-hint">
                问任何学习问题。Cortex 会结合你的画像、当前薄弱点和知识库回答。
              </div>
            )}
            {messages.map((m) => (
              <div key={m.id} className={`bubble bubble--${m.role}`}>
                {m.content}
              </div>
            ))}
            {streaming && draft && <div className="bubble bubble--assistant bubble--streaming">{draft}▌</div>}
            <div ref={bottomRef} />
          </div>

          <div className="chat-panel__input">
            <input
              className="input"
              placeholder="输入你的问题…（Enter 发送）"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && send()}
              disabled={streaming || !convId}
            />
            {streaming ? (
              <button className="btn btn--danger" onClick={stopGenerate}>
                停止
              </button>
            ) : (
              <button className="btn" onClick={send} disabled={!input.trim() || !convId}>
                发送
              </button>
            )}
          </div>
        </div>
      )}
    </>
  )
}
