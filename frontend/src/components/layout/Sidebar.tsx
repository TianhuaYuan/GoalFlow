import { NavLink } from 'react-router-dom'
import { PanelLeftClose } from 'lucide-react'
import { NAV } from './nav'
import { BrandMark } from './Brand'
import { cn } from '../../lib/cn'

// 可拖拽标签侧栏：展示带文字的导航；宽度由 AppShell 的拖拽手柄控制（200–340px）。
// 桌面端常驻（当 sidebarOpen 时）；移动端隐藏（改用抽屉）。
export function Sidebar({ width, onCollapse }: { width: number; onCollapse: () => void }) {
  return (
    <aside
      className="hidden h-screen shrink-0 flex-col border-r border-border bg-surface md:flex"
      style={{ width }}
    >
      <div className="flex h-[60px] items-center justify-between border-b border-border px-3">
        <BrandMark />
        <button
          onClick={onCollapse}
          className="flex h-8 w-8 items-center justify-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-text"
          title="折叠侧栏"
          aria-label="折叠侧栏"
        >
          <PanelLeftClose size={18} strokeWidth={1.9} />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto p-2" aria-label="主导航">
        {NAV.map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            className={({ isActive }) =>
              cn(
                'mb-0.5 flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium text-muted transition-colors hover:bg-surface-2 hover:text-text',
                isActive && 'bg-primary-soft text-primary',
              )
            }
          >
            <n.icon size={18} strokeWidth={1.9} className="shrink-0" />
            <span className="truncate">{n.label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-border px-3 py-3 text-[11px] text-muted">
        本地 AI 学习规划工具
      </div>
    </aside>
  )
}
