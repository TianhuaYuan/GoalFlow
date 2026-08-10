import { useEffect, useState, type ReactNode } from 'react'
import { Menu, PanelLeft, PanelRight, X } from 'lucide-react'
import { useLocation } from 'react-router-dom'
import { api } from '../../api'
import type { UsageSummary } from '../../types'
import { NAV } from './nav'
import { Sidebar } from './Sidebar'
import { RightPanel } from './RightPanel'
import { SearchPalette } from './SearchPalette'
import ChatBox from '../ChatBox'

export function AppShell({ children }: { children: ReactNode }) {
  const location = useLocation()
  const [sidebarOpen, setSidebarOpen] = useState(() => localStorage.getItem('cortex-sidebar-open') !== 'false')
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [rightOpen, setRightOpen] = useState(() => {
    const saved = localStorage.getItem('cortex-right-panel')
    if (saved !== null) return saved === 'true'
    return window.matchMedia('(min-width: 901px)').matches
  })
  const [usage, setUsage] = useState<UsageSummary | null>(null)
  const [searchOpen, setSearchOpen] = useState(false)
  const current = NAV.find((item) => item.to === location.pathname) ?? NAV.find((item) => item.to === '/')

  useEffect(() => {
    localStorage.setItem('cortex-sidebar-open', sidebarOpen ? 'true' : 'false')
  }, [sidebarOpen])

  useEffect(() => {
    localStorage.setItem('cortex-right-panel', rightOpen ? 'true' : 'false')
  }, [rightOpen])

  useEffect(() => {
    api.get<UsageSummary>('/usage/summary').then(setUsage).catch(() => {})
  }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearchOpen(true)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setMobileNavOpen(false)
      setRightOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  return (
    <div className="ow-shell">
      <div className={`ow-desktop-sidebar${sidebarOpen ? '' : ' ow-desktop-sidebar--closed'}`}>
        <Sidebar onCollapse={() => setSidebarOpen(false)} onSearch={() => setSearchOpen(true)} />
      </div>

      {mobileNavOpen && (
        <>
          <button className="ow-drawer-backdrop" onClick={() => setMobileNavOpen(false)} aria-label="关闭导航" />
          <div className="ow-mobile-sidebar">
            <Sidebar mobile onCollapse={() => setMobileNavOpen(false)} onSearch={() => { setMobileNavOpen(false); setSearchOpen(true) }} />
          </div>
        </>
      )}

      {rightOpen && <button className="ow-workbench-backdrop" onClick={() => setRightOpen(false)} aria-label="Close learning workbench" type="button" />}

      <div className="ow-main">
        <header className="ow-topbar">
          <div className="ow-topbar__left">
            <button
              className="ow-icon-button ow-mobile-only"
              onClick={() => setMobileNavOpen(true)}
              aria-label="打开导航"
              type="button"
            >
              <Menu size={18} />
            </button>
            {!sidebarOpen && (
              <button className="ow-icon-button ow-desktop-only" onClick={() => setSidebarOpen(true)} aria-label="展开导航" type="button">
                <PanelLeft size={18} />
              </button>
            )}
            <div className="ow-breadcrumb">
              <span className="ow-breadcrumb__root">CORTEX</span>
              <span className="ow-breadcrumb__slash">/</span>
              <strong>{current?.label ?? '概览'}</strong>
            </div>
          </div>
          <div className="ow-topbar__right">
            <span className="ow-live-status"><i /> Local runtime</span>
            <span className="ow-topbar__usage">{usage ? `${usage.total_tokens.toLocaleString()} tokens` : '本地学习空间'}</span>
            <button
              className={`ow-icon-button${rightOpen ? ' ow-icon-button--active' : ''}`}
              onClick={() => setRightOpen((open) => !open)}
              aria-label="切换学习工作台"
              title="学习工作台"
              type="button"
            >
              <PanelRight size={18} />
            </button>
          </div>
        </header>

        <main className="ow-content">
          <div className="ow-content__inner">{children}</div>
        </main>
      </div>

      <RightPanel open={rightOpen} onClose={() => setRightOpen(false)} />
      {location.pathname !== '/' && <ChatBox />}
      <SearchPalette open={searchOpen} onClose={() => setSearchOpen(false)} />

      {mobileNavOpen && (
        <button className="ow-mobile-close" onClick={() => setMobileNavOpen(false)} aria-label="关闭导航" type="button">
          <X size={16} />
        </button>
      )}
    </div>
  )
}
