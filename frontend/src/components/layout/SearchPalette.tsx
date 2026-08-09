import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowRight, Command, Search, X } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { NAV_GROUPS } from './nav'

export function SearchPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [query, setQuery] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()
  const items = useMemo(
    () => NAV_GROUPS.flatMap((group) => group.items.map((item) => ({ ...item, group: group.label })))
      .filter((item) => !query || `${item.label} ${item.group}`.toLowerCase().includes(query.toLowerCase())),
    [query],
  )

  useEffect(() => {
    if (!open) return
    setQuery('')
    requestAnimationFrame(() => inputRef.current?.focus())
  }, [open])

  useEffect(() => {
    if (!open) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, onClose])

  if (!open) return null

  const go = (path: string) => {
    navigate(path)
    onClose()
  }

  return (
    <div className="ow-search-overlay" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="ow-search-palette" role="dialog" aria-modal="true" aria-label="搜索学习内容">
        <div className="ow-search-palette__input">
          <Search size={18} />
          <input aria-label="搜索学习内容" ref={inputRef} value={query} onChange={(event) => setQuery(event.target.value)} placeholder="跳转到页面或搜索功能…" />
          <button className="ow-icon-button" onClick={onClose} aria-label="关闭搜索" type="button"><X size={16} /></button>
        </div>
        <div className="ow-search-palette__hint"><Command size={12} /> 快速导航 <span>Esc 关闭</span></div>
        <div className="ow-search-palette__results">
          {items.length === 0 && <div className="ow-search-empty">没有匹配的学习入口</div>}
          {items.map((item) => (
            <button className="ow-search-result" key={item.to} onClick={() => go(item.to)} type="button">
              <span className="ow-search-result__icon"><item.icon size={16} /></span>
              <span><strong>{item.label}</strong><small>{item.group}</small></span>
              <ArrowRight size={14} />
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
