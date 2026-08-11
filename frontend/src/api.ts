const BASE = '/api'
export interface RequestOptions extends RequestInit { timeoutMs?: number; idempotencyKey?: string }

function errorMessage(payload: unknown, status: number): string {
  if (payload && typeof payload === 'object') {
    const body = payload as { message?: unknown; detail?: unknown }
    const value = body.message ?? body.detail
    if (typeof value === 'string') return value
    if (Array.isArray(value)) return value.map((item) => typeof item === 'string' ? item : (item as { msg?: string })?.msg ?? '请求参数无效').join('；')
  }
  return `请求失败 (${status})`
}

async function request<T>(path: string, options?: RequestOptions): Promise<T> {
  const token = localStorage.getItem('cortex-access-token')
  const controller = options?.signal ? undefined : new AbortController()
  const timeout = options?.timeoutMs ? window.setTimeout(() => controller?.abort(), options.timeoutMs) : undefined
  const { timeoutMs: _timeoutMs, idempotencyKey, ...fetchOptions } = options ?? {}
  const resp = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(fetchOptions.headers ?? {}) },
    signal: controller?.signal ?? fetchOptions.signal,
    ...fetchOptions,
  })
  if (timeout) window.clearTimeout(timeout)
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(errorMessage(body, resp.status))
  }
  return resp.json()
}

async function upload<T>(path: string, body: FormData): Promise<T> {
  const resp = await fetch(`${BASE}${path}`, { method: 'POST', body })
  if (!resp.ok) {
    const payload = await resp.json().catch(() => ({}))
    throw new Error(errorMessage(payload, resp.status))
  }
  return resp.json()
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: 'POST', body: JSON.stringify(body ?? {}) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'PUT', body: JSON.stringify(body ?? {}) }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'PATCH', body: JSON.stringify(body ?? {}) }),
  del: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
  upload: <T>(path: string, body: FormData) => upload<T>(path, body),
}

export function saveAccessToken(token: string) { localStorage.setItem('cortex-access-token', token) }
export function clearAccessToken() { localStorage.removeItem('cortex-access-token') }

/* ---------- SSE 流式消费（从 ChatBox 抽出，AgentStudio 复用） ---------- */

export interface ConsumeSSEOptions {
  method?: 'GET' | 'POST'
  body?: unknown
  signal?: AbortSignal
  /** 每个 SSE 事件回调。type 优先取 `event:` 行，无则回退 data.type（兼容对话流）。 */
  onEvent: (type: string, data: Record<string, unknown>) => void
}

/** 解析一个 SSE 块（`event:\ndata:` 分隔的行集合，含 `: ` 注释/填充行）。 */
function parseSSEBlock(block: string): { type: string | null; data: unknown } {
  let type: string | null = null
  let dataJson: string | null = null
  for (const line of block.split('\n')) {
    if (line.startsWith(':')) continue // 注释/填充（~1KB 刷缓冲区）
    if (line.startsWith('event: ')) type = line.slice(7).trim()
    else if (line.startsWith('data: ')) dataJson = line.slice(6)
  }
  if (dataJson === null) return { type, data: null }
  let data: unknown = dataJson
  try {
    data = JSON.parse(dataJson)
  } catch {
    /* 非 JSON（如心跳注释）原样透传 */
  }
  return { type, data }
}

/**
 * 消费一条 SSE 流（fetch + getReader + TextDecoder）。
 * 兼容两种协议：
 * - agent 编排：`event: X\ndata: {json}\n` + 填充 + `\n\n`（cr-agent 协议）
 * - 对话流：纯 `data: {json}\n\n`（type 回退 data.type）
 */
export async function consumeSSE(path: string, opts: ConsumeSSEOptions): Promise<void> {
  const token = localStorage.getItem('cortex-access-token')
  const resp = await fetch(`${BASE}${path}`, {
    method: opts.method ?? 'GET',
    headers: { ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    signal: opts.signal,
  })
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}))
    throw new Error(errorMessage(body, resp.status))
  }
  if (!resp.body) return
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const blocks = buf.split('\n\n')
    buf = blocks.pop() ?? ''
    for (const block of blocks) {
      const { type, data } = parseSSEBlock(block)
      if (data === null || data === undefined) continue
      const dataObj = typeof data === 'object' ? (data as Record<string, unknown>) : { value: data }
      const finalType = type ?? (dataObj.type as string | undefined) ?? 'message'
      opts.onEvent(finalType, dataObj)
    }
  }
}
