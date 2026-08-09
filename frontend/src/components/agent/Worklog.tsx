import { memo, useState, type ReactNode } from 'react'
import { ToolCallCard, type ToolCallItem } from './ToolCallCard'

/* ---------- Agent 工作日志（工具/活动卡片组） ----------
 * 分组折叠设计精简自 assistant-ui packages/ui/src/components/assistant-ui/tool-group.tsx（MIT）；
 * 卡片形态同 tool-fallback；事件矩阵灵感来自 hermes-webui messages.js _wireSSE 的
 * Compact Worklog / Transparent Stream 双模式——默认折叠成 "N 项活动"，展开逐条卡片。 */

interface WorklogProps {
  items: ToolCallItem[]
  title?: string
  defaultOpen?: boolean
}

export const Worklog = memo(function Worklog({
  items,
  title = 'Agent 活动',
  defaultOpen = false,
}: WorklogProps) {
  const [open, setOpen] = useState(defaultOpen)
  const running = items.filter((i) => i.status === 'running').length
  if (items.length === 0) return null
  const knownIds = new Set(items.map((item) => item.id))
  const children = new Map<string, ToolCallItem[]>()
  for (const item of items) {
    if (!item.parentId || !knownIds.has(item.parentId)) continue
    const siblings = children.get(item.parentId) ?? []
    siblings.push(item)
    children.set(item.parentId, siblings)
  }
  const renderItem = (item: ToolCallItem, depth = 0): ReactNode => (
    <div key={item.id} className={depth > 0 ? 'worklog__child' : undefined}>
      <ToolCallCard item={item} />
      {(children.get(item.id) ?? []).map((child) => renderItem(child, depth + 1))}
    </div>
  )
  const roots = items.filter((item) => !item.parentId || !knownIds.has(item.parentId))

  return (
    <div className="worklog">
      <div
        className="worklog__head"
        role="button"
        tabIndex={0}
        aria-expanded={open}
        aria-label={open ? `收起${title}` : `展开${title}`}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault()
            setOpen((o) => !o)
          }
        }}
      >
        {running > 0 && <span className="worklog__spinner" />}
        <span className="worklog__title">{title}</span>
        <span className="worklog__count">
          {items.length} 项{running > 0 ? ` · ${running} 运行中` : ''}
        </span>
        <span className="worklog__chev">{open ? '▾' : '▸'}</span>
      </div>
      {open && (
        <div className="worklog__items">
          {roots.map((item) => renderItem(item))}
        </div>
      )}
    </div>
  )
})
