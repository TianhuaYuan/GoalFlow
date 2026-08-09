import { useEffect, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { Menu, PanelRight, X, Zap } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { api } from '../../api'
import type { UsageSummary } from '../../types'
import { NAV } from './nav'
import { BrandMark } from './Brand'
import { IconRail } from './IconRail'
import { Sidebar } from './Sidebar'
import { RightPanel } from './RightPanel'
import ChatBox from '../ChatBox'
import { cn } from '../../lib/cn'

const SIDEBAR_MIN = 200
const SIDEBAR_MAX = 340

// 应用外壳（Open WebUI 式三栏）：图标栏 + 可拖拽标签侧栏 + 主区 + 学习工作台 + 全局对话。
// 桌面端三栏常驻；移动端图标栏/侧栏收为底部触发抽屉，主区占满。
export function AppShell({ children }: { children: ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(() => localStorage.getItem('cortex-sidebar-open') !== 'false')
  const [sidebarWidth, setSidebarWidth] = useState(() => {
    const w = Number(localStorage.getItem('cortex-sidebar-w'))
    return Number.isFinite(w) && w >= SIDEBAR_MIN && w <= SIDEBAR_MAX ? w : 248
  })
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [rightOpen, setRightOpen] = useState(() => localStorage.getItem('cortex-right-panel') !== 'false')
  const [usage, setUsage] = useState<UsageSummary | null>(null)

  useEffect(() => {
    localStorage.setItem('cortex-sidebar-open', sidebarOpen ? 'true' : 'false')
  }, [sidebarOpen])
  useEffect(() => {
    localStorage.setItem('cortex-right-panel', rightOpen ? 'true' : 'false')
  }, [rightOpen])
  useEffect(() => {
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(() => {})
  }, [])

  const startResize = (e: React.PointerEvent) => {
    e.preventDefault()
    const startX = e.clientX
    const onMove = (ev: PointerEvent) => {
      const next = Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, sidebarWidth + ev.clientX - startX))
      setSidebarWidth(next)
    }
    const onUp = () => {
      document.removeEventListener('pointermove', onMove)
      document.removeEventListener('pointerup', onUp)
      // 用函数式更新拿到最新宽度再持久化
      setSidebarWidth((w) => {
        localStorage.setItem('cortex-sidebar-w', String(w))
        return w
      })
    }
    document.addEventListener('pointermove', onMove)
    document.addEventListener('pointerup', onUp)
  }

  return (
    <div className="flex h-screen overflow-hidden bg-bg text-text">
      <IconRail onCollapse={() => setSidebarOpen(false)} />

      {sidebarOpen && <Sidebar width={sidebarWidth} onCollapse={() => setSidebarOpen(false)} />}

      {sidebarOpen && (
        <div
          onPointerDown={startResize}
          className="group relative hidden w-1 shrink-0 cursor-col-resize md:block"
          role="separator"
          aria-orientation="vertical"
          aria-label="拖拽调整侧栏宽度"
        >
          <div className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-border transition-colors group-hover:bg-primary" />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-[52px] shrink-0 items-center justify-between border-b border-border bg-surface px-4">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setMobileNavOpen(true)}
              className="flex h-9 w-9 items-center justify-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-text md:hidden"
              aria-label="打开菜单"
            >
              <Menu size={20} />
            </button>
            <span className="text-sm text-muted">职业教练 · 学习教练</span>
          </div>
          <div className="flex items-center gap-2">
            {usage && (
              <span
                className="hidden items-center gap-1.5 rounded-full border border-border bg-surface-2 px-3 py-1 text-xs text-muted sm:inline-flex"
                title="本月 token 用量"
              >
                <Zap size={13} className="text-primary" />
                {usage.total_tokens.toLocaleString()} tokens
              </span>
            )}
            <button
              onClick={() => setRightOpen((o) => !o)}
              className={cn(
                'flex h-9 w-9 items-center justify-center rounded-lg transition-colors',
                rightOpen ? 'bg-primary-soft text-primary' : 'text-muted hover:bg-surface-2 hover:text-text',
              )}
              aria-label="切换学习工作台"
              title="学习工作台"
            >
              <PanelRight size={19} />
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[1080px] px-4 py-6 md:px-6">{children}</div>
        </main>
      </div>

      <RightPanel open={rightOpen} onClose={() => setRightOpen(false)} />
      <ChatBox />

      {/* 移动端导航抽屉 */}
      <AnimatePresence>
        {mobileNavOpen && (
          <>
            <motion.div
              className="fixed inset-0 z-40 bg-black/50 md:hidden"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileNavOpen(false)}
            />
            <motion.aside
              className="fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-border bg-surface md:hidden"
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ type: 'tween', duration: 0.2 }}
            >
              <div className="flex h-[60px] items-center justify-between border-b border-border px-3">
                <BrandMark />
                <button
                  onClick={() => setMobileNavOpen(false)}
                  className="flex h-8 w-8 items-center justify-center rounded-lg text-muted transition-colors hover:bg-surface-2 hover:text-text"
                  aria-label="关闭菜单"
                >
                  <X size={18} />
                </button>
              </div>
              <nav className="flex-1 overflow-y-auto p-2">
                {NAV.map((n) => (
                  <NavLink
                    key={n.to}
                    to={n.to}
                    end={n.end}
                    onClick={() => setMobileNavOpen(false)}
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
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </div>
  )
}
