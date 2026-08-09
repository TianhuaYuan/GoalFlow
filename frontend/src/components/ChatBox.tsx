import { useEffect, useRef, useState } from 'react'
import { api, consumeSSE } from '../api'
import { useAutoScroll } from '../hooks/useAutoScroll'
import { useSmoothText } from '../hooks/useSmoothText'
import { MarkdownText } from './MarkdownText'
import { useSpeechInput } from '../hooks/useSpeechInput'
import { MessageSquare, X, Mic, Square, Send } from 'lucide-react'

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
export default function ChatBox() {
  const [open, setOpen] = useState(false)
  const [convs, setConvs] = useState<Conv[]>([])
  const [convId, setConvId] = useState<number | null>(null)
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [draftBody, setDraftBody] = useState('')
  const [draftThinking, setDraftThinking] = useState('')
  const [loading, setLoading] = useState(false)
  // 停止生成：AbortController 单例。多请求注册表抽象参考 NextChat ChatControllerPool
  // （app/client/controller.ts，key=sessionId,messageId：add/stop/stopAll/hasPending）；
  // 当前单会话单流（streaming 互斥，一次只跑一个连接），abortRef 单例已足够，保留现状。
  const abortRef = useRef<AbortController | null>(null)
  // SSE 乱序兜底（批次5 后端统一携带 seq/ts/epoch）：epoch 区分连接代，
  // 丢弃旧连接迟到事件；seq 单调校验丢弃乱序回退事件。
  const epochRef = useRef<string | null>(null)
  const lastSeqRef = useRef(-1)
  const thinkState = useRef<ThinkState>({ ...EMPTY_THINK })
  // rAF 打字机平滑（精简自 assistant-ui useSmooth）：只对"流式中"的正文平滑
  const smoothBody = useSmoothText(draftBody, streaming)
  // 自动吸底 + 用户滚动锁定（精简自 lobe-chat useAutoScroll）
  const { ref: bodyRef, handleScroll, resetScrollLock } = useAutoScroll<HTMLDivElement>({
    deps: [messages, smoothBody, draftThinking],
    enabled: open,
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
        body: { content: text },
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
    if (open) loadConvs()
  }, [open])

  return (
    <>
      {/* 浮动按钮 */}
      <button className="chat-fab" onClick={() => setOpen((o) => !o)} aria-label="有上下文问答">
        {open ? <X size={20} /> : <MessageSquare size={20} />}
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

          <div className="chat-panel__body" ref={bodyRef} onScroll={handleScroll}>
            {loading && <div className="muted">加载中…</div>}
            {!loading && messages.length === 0 && (
              <div className="muted chat-hint">
                问任何学习问题。职业教练会结合你的画像、当前薄弱点和知识库回答。
              </div>
            )}
            {messages.map((m) => (
              <div key={m.id} className={`bubble bubble--${m.role}`}>
                <BubbleContent content={m.content} />
              </div>
            ))}
            {streaming && (smoothBody || draftThinking) && (
              <div className="bubble bubble--assistant bubble--streaming">
                {draftThinking && <ThinkBlock thinking={draftThinking} streaming />}
                {smoothBody ? <MarkdownText>{smoothBody}</MarkdownText> : null}
                {smoothBody ? '▌' : ''}
              </div>
            )}
          </div>

          <div className="chat-panel__input">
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
              disabled={!speech.supported || streaming || !convId}
              title={
                !speech.supported
                  ? '当前浏览器不支持语音输入，请使用 Chrome / Edge'
                  : speech.listening
                    ? '点击停止录音'
                    : '点击开始语音输入（zh-CN）'
              }
            >
              {speech.listening ? <Square size={16} /> : <Mic size={16} />}
            </button>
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
                <Send size={16} /> 发送
              </button>
            )}
          </div>
        </div>
      )}
    </>
  )
}
