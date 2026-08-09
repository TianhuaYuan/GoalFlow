import { memo, useState } from 'react'
import { useToolCallElapsed } from '../../hooks/useToolCallElapsed'

/* ---------- 工具调用卡片 ----------
 * 精简自 assistant-ui packages/ui/src/components/assistant-ui/tool-fallback.tsx（MIT）：
 * 折叠卡片 = 状态图标 + 工具名 + 耗时 + args/结果/错误；Collapsible → 原生 <details>，
 * lucide 图标 → 文本 glyph，cn() → 模板字符串，Button → .btn。 */

export type ToolCallStatus = 'running' | 'complete' | 'incomplete'

export interface ToolCallItem {
  id: string
  parentId?: string
  name: string
  status: ToolCallStatus
  /** 进度/状态文案（Cortex worker_progress 的 message） */
  message?: string
  /** 0-100 进度 */
  pct?: number | null
  startedAt?: number
  argsText?: string
  result?: unknown
  error?: string
}

const formatDuration = (ms: number) => {
  if (ms < 1000) return '<1s'
  const s = ms / 1000
  if (s < 10) return `${(Math.floor(s * 10) / 10).toFixed(1)}s`
  if (s < 60) return `${Math.floor(s)}s`
  return `${Math.floor(s / 60)}m ${Math.floor(s % 60)}s`
}

const STATUS_GLYPH: Record<ToolCallStatus, string> = {
  running: '⟳',
  complete: '✓',
  incomplete: '✕',
}

function ToolDuration({
  startedAt,
  running,
  completedAt,
}: {
  startedAt?: number | null
  running: boolean
  completedAt?: number | null
}) {
  const elapsed = useToolCallElapsed({ startedAt, running, completedAt })
  if (elapsed === undefined) return null
  return <span className="toolcard__dur">{formatDuration(elapsed)}</span>
}

interface ToolCallCardProps {
  item: ToolCallItem
  /** requires-action 类场景默认展开 */
  defaultOpen?: boolean
}

export const ToolCallCard = memo(function ToolCallCard({
  item,
  defaultOpen = false,
}: ToolCallCardProps) {
  const [open, setOpen] = useState(defaultOpen)
  const isRunning = item.status === 'running'
  const hasBody =
    Boolean(item.argsText) || Boolean(item.message) || item.result !== undefined || Boolean(item.error)

  return (
    <details
      className={`toolcard toolcard--${item.status}${open ? ' toolcard--open' : ''}`}
      open={open}
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary className="toolcard__summary">
        <span className={`toolcard__glyph toolcard__glyph--${item.status}`}>
          {STATUS_GLYPH[item.status]}
        </span>
        <span className="toolcard__name">
          {item.name}
          {item.pct != null && <span className="toolcard__pct">{item.pct}%</span>}
        </span>
        <ToolDuration
          startedAt={item.startedAt}
          running={isRunning}
          completedAt={isRunning ? null : Date.now()}
        />
        {hasBody && <span className="toolcard__chev">{open ? '▾' : '▸'}</span>}
      </summary>
      {hasBody && (
        <div className="toolcard__body">
          {item.argsText && (
            <pre className="toolcard__block">{item.argsText}</pre>
          )}
          {item.message && <div className="toolcard__msg">{item.message}</div>}
          {item.result !== undefined && (
            <>
              <div className="toolcard__block-label">Result:</div>
              <pre className="toolcard__block">
                {typeof item.result === 'string'
                  ? item.result
                  : JSON.stringify(item.result, null, 2)}
              </pre>
            </>
          )}
          {item.error && <div className="toolcard__error">⚠️ {item.error}</div>}
        </div>
      )}
    </details>
  )
})
