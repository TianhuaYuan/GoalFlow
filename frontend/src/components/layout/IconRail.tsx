import { NavLink } from 'react-router-dom'
import { PanelLeftClose } from 'lucide-react'
import { Tooltip } from '../ui/Tooltip'
import { NAV } from './nav'
import { BrandMark } from './Brand'
import { ThemeToggle } from './ThemeToggle'
import { cn } from '../../lib/cn'

// 图标栏（Open WebUI 式）：仅图标，固定 60px；激活项用表单蓝高亮 + 左侧蓝色指示条。
// 桌面端常驻；折叠按钮收起右侧标签侧栏，仅留图标栏。移动端隐藏（改用抽屉）。
export function IconRail({ onCollapse }: { onCollapse: () => void }) {
  return (
    <nav
      className="hidden h-screen w-[60px] shrink-0 flex-col items-center gap-2 border-r border-border bg-surface py-3 md:flex"
      aria-label="主导航"
    >
      <BrandMark compact />

      <div className="flex flex-1 flex-col items-center gap-1">
        {NAV.map((n) => (
          <Tooltip key={n.to} content={n.label} side="right">
            <NavLink
              to={n.to}
              end={n.end}
              className={({ isActive }) =>
                cn(
                  'group relative flex h-11 w-11 items-center justify-center rounded-xl text-muted transition-colors hover:bg-surface-2 hover:text-text',
                  isActive && 'bg-primary-soft text-primary',
                )
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span className="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r bg-primary" />
                  )}
                  <n.icon size={20} strokeWidth={1.9} />
                </>
              )}
            </NavLink>
          </Tooltip>
        ))}
      </div>

      <div className="flex flex-col items-center gap-1">
        <button
          onClick={onCollapse}
          className="flex h-10 w-10 items-center justify-center rounded-xl text-muted transition-colors hover:bg-surface-2 hover:text-text"
          title="折叠侧栏"
          aria-label="折叠侧栏"
        >
          <PanelLeftClose size={19} strokeWidth={1.9} />
        </button>
        <ThemeToggle />
      </div>
    </nav>
  )
}
