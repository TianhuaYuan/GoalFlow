import { useEffect, useRef, useState } from 'react'
import { api, consumeSSE } from '../api'
import { useAutoScroll } from '../hooks/useAutoScroll'
import { useSmoothText } from '../hooks/useSmoothText'
import { MarkdownText } from './MarkdownText'
import { useSpeechInput } from '../hooks/useSpeechInput'
import { Check, MessageSquare, Mic, Paperclip, Pencil, Send, Square, Trash2, X } from 'lucide-react'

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
interface Attachment {
  id: number
  material_id: number
  name: string
  chars: number
  created_at: string | null
}

/* ---------- 推理态（<think>...</think>）解析：设计自 NextChat streamWithThink ---------- */

interface ThinkState {
  pending: string // 尚未归类到正文/推理的缓冲（可能含未完成的标签前缀）
  mode: 'body' | 'think'
  thinking: string
  body: string
}

const EMPTY_THINK: ThinkState = { pending: '', mode: 'body', thinking: '', body: '' }

/** s 结尾是 token 的未完成前缀时返回该前缀长度（用于把未闭合标签留在缓冲），否则 0。 */
function prefixKeepLen(s: string, token: string): number {
  const max = Math.min(s.length, token.length)
  for (let i = max; i > 0; i--) {
    if (token.startsWith(s.slice(s.length - i))) return i
  }
  return 0
}

/** 流式增量喂入 think 状态机：把 <think>...</think> 推理块与正文分离。
 *  设计自 NextChat streamWithThink 的标签切分逻辑（onmessage 内处理）。 */
function feedThinkChunk(prev: ThinkState, delta: string): ThinkState {
  const s = { ...prev }
  s.pending += delta
  for (;;) {
    if (s.mode === 'body') {
      const i = s.pending.indexOf('<think>')
      if (i === -1) {
        const keep = prefixKeepLen(s.pending, '<think>')
        if (keep > 0) {
          s.body += s.pending.slice(0, s.pending.length - keep)
          s.pending = s.pending.slice(s.pending.length - keep)
        } else {
          s.body += s.pending
          s.pending = ''
        }
        break
      }
      s.body += s.pending.slice(0, i)
      s.pending = s.pending.slice(i + 7)
      s.mode = 'think'
    } else {
      const i = s.pending.indexOf('</think>')
      if (i === -1) {
        const keep = prefixKeepLen(s.pending, '</think>')
        if (keep > 0) {
          s.thinking += s.pending.slice(0, s.pending.length - keep)
          s.pending = s.pending.slice(s.pending.length - keep)
        } else {
          s.thinking += s.pending
          s.pending = ''
        }
        break
      }
      s.thinking += s.pending.slice(0, i)
      s.pending = s.pending.slice(i + 8)
      s.mode = 'body'
    }
  }
  return s
}

/** 渲染已完成文本时一次性解析：抽离 <think>...</think> 推理块，正文去标签。 */
function parseThink(text: string): { thinking: string; body: string } {
  let thinking = ''
  let body = ''
  let mode: 'body' | 'think' = 'body'
  let rest = text
  for (;;) {
    if (mode === 'body') {
      const i = rest.indexOf('<think>')
      if (i === -1) {
        body += rest
        break
      }
      body += rest.slice(0, i)
      rest = rest.slice(i + 7)
      mode = 'think'
    } else {
      const i = rest.indexOf('</think>')
      if (i === -1) {
        thinking += (thinking ? '\n\n' : '') + rest
        break
      }
      thinking += (thinking ? '\n\n' : '') + rest.slice(0, i)
      rest = rest.slice(i + 8)
      mode = 'body'
    }
  }
  return { thinking: thinking.trim(), body }
}

/** 推理块：折叠成「思考中」可展开块（原生 details/summary 折叠）。 */
function ThinkBlock({ thinking, streaming }: { thinking: string; streaming?: boolean }) {
  return (
    <details className={streaming ? 'think-block think-block--streaming' : 'think-block'}>
      <summary className="think-block__summary">
        <span className="think-block__dot" />
        思考中
        <span className="think-block__hint">展开/收起</span>
      </summary>
      <div className="think-block__content">{thinking}</div>
    </details>
  )
}

/** 消息正文渲染：推理块与正文分离展示（markdown 渲染）。 */
function BubbleContent({ content }: { content: string }) {
  const { thinking, body } = parseThink(content)
  return (
    <>
      {thinking && <ThinkBlock thinking={thinking} />}
      {body ? <MarkdownText>{body}</MarkdownText> : null}
    </>
  )
}

/** 全局对话浮动框（有上下文问答）—— 右下角唤起，SSE 流式渲染。 */
export default function ChatBox({ fullPage = false }: { fullPage?: boolean }) {
  const [open, setOpen] = useState(fullPage)
  const [convs, setConvs] = useState<Conv[]>([])
  const [convId, setConvId] = useState<number | null>(null)
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [draftBody, setDraftBody] = useState('')
  const [draftThinking, setDraftThinking] = useState('')
  const [loading, setLoading] = useState(false)
  const [attachments, setAttachments] = useState<Attachment[]>([])
  const [uploading, setUploading] = useState(false)
  const [editingConv, setEditingConv] = useState<Conv | null>(null)
  const [titleDraft, setTitleDraft] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<Conv | null>(null)
  const [actionError, setActionError] = useState('')
  const fileRef = useRef<HTMLInputElement>(null)
  // 停止生成：AbortController 单例。多请求注册表抽象参考 NextChat ChatControllerPool
  // （app/client/controller.ts，key=sessionId,messageId：add/stop/stopAll/hasPending）；
  // 当前单会话单流（streaming 互斥，一次只跑一个连接），abortRef 单例已足够，保留现状。
  const abortRef = useRef<AbortController | null>(null)
  // SSE 乱序兜底（批次5 后端统一携带 seq/ts/epoch）：epoch 区分连接代，
  // 丢弃旧连接迟到事件；seq 单调校验丢弃乱序回退事件。
  const epochRef = useRef<string | null>(null)
  const lastSeqRef = useRef(-1)
  const thinkState = useRef<ThinkState>({ ...EMPTY_THINK })
  const bootstrappedRef = useRef(false)
  // rAF 打字机平滑（精简自 assistant-ui useSmooth）：只对"流式中"的正文平滑
  const smoothBody = useSmoothText(draftBody, streaming)
  // 自动吸底 + 用户滚动锁定（精简自 lobe-chat useAutoScroll）
  const { ref: bodyRef, handleScroll, resetScrollLock } = useAutoScroll<HTMLDivElement>({
    deps: [messages, smoothBody, draftThinking],
    enabled: open || fullPage,
  })

  const speech = useSpeechInput()
  const prevListeningRef = useRef(speech.listening)

  // 录音结束（listening true→false）时把已识别文本填入输入框
  useEffect(() => {
    if (prevListeningRef.current && !speech.listening) {
      const t = speech.transcript.trim()
      if (t) setInput((prev) => (prev.trim() ? `${prev.trim()} ${t}` : t))
    }
    prevListeningRef.current = speech.listening
  }, [speech.listening, speech.transcript])

  const stopGenerate = () => {
    abortRef.current?.abort()
  }

  const resetStream = () => {
    thinkState.current = { ...EMPTY_THINK }
    setDraftBody('')
    setDraftThinking('')
    epochRef.current = null
    lastSeqRef.current = -1
  }

  const loadConvs = async (pickId?: number) => {
    try {
      const r = await api.get<{ conversations: Conv[] }>('/conversations')
      setConvs(r.conversations)
      const target = pickId ?? (r.conversations.length ? r.conversations[0].id : null)
      if (target) await selectConv(target)
      else {
        const created = await api.post<{ conversation: Conv }>('/conversations', {})
        setConvs([created.conversation])
        await selectConv(created.conversation.id)
      }
    } catch {
      /* 后端未起 */
    }
  }

  const loadAttachments = async (id: number) => {
    try {
      const result = await api.get<{ attachments: Attachment[] }>(`/conversations/${id}/attachments`)
      setAttachments(result.attachments)
    } catch {
      setAttachments([])
    }
  }

  const selectConv = async (id: number) => {
    setConvId(id)
    setLoading(true)
    try {
      const r = await api.get<{ messages: Msg[] }>(`/conversations/${id}`)
      setMessages(r.messages)
      await loadAttachments(id)
    } catch {
      setAttachments([])
    } finally {
      setLoading(false)
    }
    setDraftBody('')
    setDraftThinking('')
    resetScrollLock()
  }

  const newConv = async () => {
    try {
      const r = await api.post<{ conversation: Conv }>('/conversations', {})
      await loadConvs(r.conversation.id)
    } catch {
      /* noop */
    }
  }

  const renameConversation = async () => {
    if (!editingConv || !titleDraft.trim()) return
    try {
      setActionError('')
      const result = await api.patch<{ conversation: Conv }>(`/conversations/${editingConv.id}`, { title: titleDraft.trim() })
      setConvs((current) => current.map((item) => item.id === result.conversation.id ? { ...item, ...result.conversation } : item))
      setEditingConv(null)
      setTitleDraft('')
    } catch {
      setActionError('重命名失败，请重试。')
    }
  }

  const deleteConversation = async () => {
    if (!deleteTarget || streaming) return
    const deletedId = deleteTarget.id
    try {
      setActionError('')
      await api.del(`/conversations/${deletedId}`)
      const remaining = convs.filter((item) => item.id !== deletedId)
      setConvs(remaining)
      setDeleteTarget(null)
      if (convId === deletedId) {
        if (remaining[0]) await selectConv(remaining[0].id)
        else await newConv()
      }
    } catch {
      setActionError('删除失败，会话仍然保留。')
    }
  }

  const uploadAttachment = async (file: File) => {
    if (!convId || uploading || streaming) return
    const extension = file.name.split('.').pop()?.toLowerCase()
    if (!extension || !['pdf', 'txt', 'md'].includes(extension)) { setActionError('仅支持 PDF、TXT 和 Markdown 文件。'); return }
    setUploading(true)
    try {
      setActionError('')
      const form = new FormData()
      form.append('file', file)
      const result = await api.upload<{ attachment: Attachment }>(`/conversations/${convId}/attachments`, form)
      setAttachments((current) => current.some((item) => item.id === result.attachment.id) ? current : [...current, result.attachment])
    } catch {
      setActionError('附件上传失败，请检查文件大小和格式后重试。')
    } finally {
      setUploading(false)
    }
  }

  const removeAttachment = async (attachment: Attachment) => {
    if (!convId || uploading || streaming) return
    try {
      setActionError('')
      await api.del(`/conversations/${convId}/attachments/${attachment.id}`)
      setAttachments((current) => current.filter((item) => item.id !== attachment.id))
    } catch {
      setActionError('附件移除失败，请重试。')
    }
  }

  const send = async () => {
    const text = input.trim()
    if (!text || !convId || streaming) return
    setMessages((m) => [...m, { id: -Date.now(), role: 'user', content: text }])
    setInput('')
    setStreaming(true)
    resetStream()
    let assistantId = -1

    const handleEvent = (evt: Record<string, unknown>) => {
      // 乱序兜底：只认当前连接代（epoch）的事件；seq 回退视为乱序丢弃。
      if (typeof evt.epoch === 'string') {
        if (epochRef.current === null) {
          epochRef.current = evt.epoch
          lastSeqRef.current = -1
        } else if (evt.epoch !== epochRef.current) {
          return
        }
        if (typeof evt.seq === 'number') {
          if (evt.seq < lastSeqRef.current) return
          lastSeqRef.current = evt.seq
        }
      }

      if (evt.type === 'token') {
        // 推理态渲染：delta 喂入 think 状态机，正文与「思考中」块分离
        const next = feedThinkChunk(thinkState.current, String(evt.delta ?? ''))
        thinkState.current = next
        setDraftBody(next.body)
        setDraftThinking(next.thinking)
      } else if (evt.type === 'done') {
        assistantId = Number(evt.message_id)
        setMessages((m) => [
          ...m,
          { id: assistantId, role: 'assistant', content: String(evt.content ?? '') },
        ])
        resetStream()
      } else if (evt.type === 'error') {
        setMessages((m) => [
          ...m,
          { id: -Date.now(), role: 'assistant', content: `⚠️ ${String(evt.message ?? '生成失败')}` },
        ])
        resetStream()
      }
    }

    const controller = new AbortController()
    abortRef.current = controller
    try {
      // 统一走 consumeSSE（从 ChatBox 抽出）：event 类型回退 data.type，行为逐字等价
      await consumeSSE(`/conversations/${convId}/chat`, {
        method: 'POST',
        body: { content: text, attachment_ids: attachments.map((attachment) => attachment.id) },
        signal: controller.signal,
        onEvent: (_type, data) => handleEvent(data),
      })
    } catch (err) {
      const aborted = (err as Error).name === 'AbortError'
      const think = thinkState.current
      // 中止时保留已流式收到的正文与推理块（推理包回 <think> 标签，渲染时还原）
      const body = aborted
        ? think.body
          ? think.body + '\n\n⏹ 已停止生成'
          : '⏹ 已停止生成'
        : '⚠️ 网络错误，请确认后端已启动'
      const content =
        aborted && think.thinking.trim() ? `<think>${think.thinking}</think>\n\n${body}` : body
      setMessages((m) => [...m, { id: -Date.now(), role: 'assistant', content }])
      resetStream()
    }
    setStreaming(false)
    abortRef.current = null
    loadConvs(convId)
  }

  useEffect(() => {
    if (!(open || fullPage) || bootstrappedRef.current) return
    bootstrappedRef.current = true
    loadConvs()
  }, [open, fullPage])

  const chatPanel = (
    <div className={`chat-panel${fullPage ? ' chat-panel--page' : ''}`}>
      <div className="chat-panel__head">
        <div className="chat-panel__title"><span className="chat-panel__orb"><MessageSquare size={16} /></span><span><strong>Cortex</strong><small>上下文学习助手 · 本地运行</small></span></div>
        <div className="row">
          <span className="chat-panel__context">画像 · 盲点 · 知识库</span>
          <button className="btn btn--sm btn--ghost" onClick={newConv}>新对话</button>
          {!fullPage && <button className="ow-icon-button" onClick={() => setOpen(false)} aria-label="关闭对话" type="button"><X size={16} /></button>}
        </div>
      </div>

      <div className="chat-panel__convs">
        <span className="chat-panel__convs-label">对话</span>
        {convs.slice(0, 8).map((c) => (
          <div className={`chat-conversation${c.id === convId ? ' chat-conversation--active' : ''}`} key={c.id}>
            <button className="chip" onClick={() => selectConv(c.id)} type="button">{c.title}</button>
            <button className="chat-conversation__action" onClick={() => { setEditingConv(c); setTitleDraft(c.title) }} aria-label={`重命名${c.title}`} title="重命名" type="button"><Pencil size={12} /></button>
            <button className="chat-conversation__action chat-conversation__action--danger" onClick={() => setDeleteTarget(c)} aria-label={`删除${c.title}`} title="删除" type="button"><Trash2 size={12} /></button>
          </div>
        ))}
      </div>

      <div className="chat-panel__body" ref={bodyRef} onScroll={handleScroll}>
        {loading && <div className="muted">加载上下文…</div>}
        {!loading && messages.length === 0 && (
          <div className="chat-empty">
            <div className="chat-empty__orb"><MessageSquare size={24} /></div>
            <h1>今天想一起解决什么？</h1>
            <p>我会结合你的学习目标、薄弱点和知识库，给出带上下文的回答。</p>
            <div className="chat-suggestions"><button onClick={() => setInput('帮我安排今天的学习任务')} type="button">安排今天的学习任务</button><button onClick={() => setInput('分析我最近的认知盲区')} type="button">分析最近的认知盲区</button></div>
          </div>
        )}
        {messages.map((m) => <div key={m.id} className={`bubble bubble--${m.role}`}><BubbleContent content={m.content} /></div>)}
        {streaming && (smoothBody || draftThinking) && (
          <div className="bubble bubble--assistant bubble--streaming">
            {draftThinking && <ThinkBlock thinking={draftThinking} streaming />}
            {smoothBody ? <MarkdownText>{smoothBody}</MarkdownText> : null}
            {smoothBody ? '▌' : ''}
          </div>
        )}
      </div>

      {attachments.length > 0 && <div className="chat-attachments" aria-label="当前会话附件">
        {attachments.map((attachment) => <span className="chat-attachment" key={attachment.id}>
          <Paperclip size={12} /><span title={attachment.name}>{attachment.name}</span>
          <button onClick={() => removeAttachment(attachment)} aria-label={`移除附件${attachment.name}`} disabled={uploading || streaming} type="button"><X size={12} /></button>
        </span>)}
      </div>}
      {actionError && <div className="chat-action-error" role="alert">{actionError}</div>}

      <div className="chat-panel__input">
        <input ref={fileRef} hidden type="file" accept=".pdf,.txt,.md" onChange={(event) => { const file = event.target.files?.[0]; if (file) uploadAttachment(file); event.target.value = '' }} />
        <button className="chat-input__tool" onClick={() => fileRef.current?.click()} disabled={uploading || streaming || !convId} aria-label="上传 PDF、TXT 或 Markdown 附件" title="上传附件" type="button"><Paperclip size={16} /></button>
        <button className={`chat-input__tool${speech.listening ? ' chat-input__tool--recording' : ''}`} onClick={() => (speech.listening ? speech.stop() : speech.start())} disabled={!speech.supported || streaming || !convId} title={!speech.supported ? '当前浏览器不支持语音输入' : '语音输入'} type="button">
          {speech.listening ? <Square size={16} /> : <Mic size={16} />}
        </button>
        <input aria-label="发送给 Cortex 的消息" className="input" placeholder="问 Cortex 一个问题…" value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send()} disabled={streaming || !convId} />
        {streaming ? <button className="chat-send chat-send--stop" onClick={stopGenerate} type="button"><Square size={15} /></button> : <button className="chat-send" onClick={send} disabled={!input.trim() || !convId} type="button"><Send size={15} /></button>}
      </div>
      <div className="chat-panel__foot">Cortex 可能会出错，请核对重要信息</div>
      {editingConv && <div className="chat-dialog-backdrop" role="presentation">
        <section className="chat-dialog" role="dialog" aria-modal="true" aria-labelledby="chat-rename-title">
          <h2 id="chat-rename-title">重命名对话</h2>
          <input className="input" value={titleDraft} onChange={(event) => setTitleDraft(event.target.value)} onKeyDown={(event) => event.key === 'Enter' && renameConversation()} autoFocus />
          <div className="chat-dialog__actions"><button className="btn btn--ghost" onClick={() => setEditingConv(null)} type="button">取消</button><button className="btn" onClick={renameConversation} disabled={!titleDraft.trim()} type="button"><Check size={14} />保存</button></div>
        </section>
      </div>}
      {deleteTarget && <div className="chat-dialog-backdrop" role="presentation">
        <section className="chat-dialog" role="dialog" aria-modal="true" aria-labelledby="chat-delete-title">
          <h2 id="chat-delete-title">删除对话？</h2>
          <p>“{deleteTarget.title}”及其消息记录将被永久删除，不能恢复。</p>
          <div className="chat-dialog__actions"><button className="btn btn--ghost" onClick={() => setDeleteTarget(null)} type="button">取消</button><button className="btn btn--danger" onClick={deleteConversation} disabled={streaming} type="button"><Trash2 size={14} />删除</button></div>
        </section>
      </div>}
    </div>
  )

  return (
    <>
      {!fullPage && <button className="chat-fab" onClick={() => setOpen((o) => !o)} aria-label="打开 Cortex 对话" type="button">{open ? <X size={20} /> : <MessageSquare size={20} />}</button>}
      {open && chatPanel}
    </>
  )
}
