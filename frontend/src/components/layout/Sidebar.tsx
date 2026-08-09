import { Link, NavLink } from 'react-router-dom'
import { ChevronRight, PanelLeftClose, Plus, Search, Settings2 } from 'lucide-react'
import { NAV_GROUPS } from './nav'
import { BrandMark } from './Brand'
import { ThemeToggle } from './ThemeToggle'
import { cn } from '../../lib/cn'

interface SidebarProps {
  mobile?: boolean
  onCollapse: () => void
  onSearch?: () => void
}

export function Sidebar({ mobile = false, onCollapse, onSearch }: SidebarProps) {
  return (
    <aside className={`ow-sidebar${mobile ? ' ow-sidebar--mobile' : ''}`}>
      <div className="ow-sidebar__brand">
        <BrandMark />
        <button className="ow-icon-button ow-sidebar__collapse" onClick={onCollapse} aria-label="收起导航" type="button">
          {mobile ? <PanelLeftClose size={17} /> : <PanelLeftClose size={17} />}
        </button>
      </div>

      <div className="ow-sidebar__actions">
        <Link className="ow-new-action" to="/agent" onClick={mobile ? onCollapse : undefined}>
          <span className="ow-new-action__icon"><Plus size={16} /></span>
          <span>新建 Agent 任务</span>
          <kbd>⌘ K</kbd>
        </Link>
        <button className="ow-search-action" type="button" onClick={onSearch}>
          <Search size={16} />
          <span>搜索学习内容</span>
          <kbd>/</kbd>
        </button>
      </div>

      <nav className="ow-sidebar__nav" aria-label="主导航">
        {NAV_GROUPS.map((group) => (
          <div className="ow-nav-group" key={group.label}>
            <div className="ow-nav-group__label">{group.label}</div>
            {group.items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={mobile ? onCollapse : undefined}
                className={({ isActive }) => cn('ow-nav-item', isActive && 'ow-nav-item--active')}
              >
                <item.icon size={17} strokeWidth={1.8} />
                <span>{item.label}</span>
                {item.to === '/agent' && <span className="ow-nav-item__dot" />}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className="ow-sidebar__recent">
        <div className="ow-nav-group__label">最近访问</div>
        <Link className="ow-recent-item" to="/tasks" onClick={mobile ? onCollapse : undefined}>
          <span className="ow-recent-item__mark ow-recent-item__mark--amber" />
          <span>今日任务</span>
          <ChevronRight size={13} />
        </Link>
        <Link className="ow-recent-item" to="/insights" onClick={mobile ? onCollapse : undefined}>
          <span className="ow-recent-item__mark ow-recent-item__mark--green" />
          <span>认知洞察</span>
          <ChevronRight size={13} />
        </Link>
      </div>

      <div className="ow-sidebar__footer">
        <Link className="ow-profile" to="/settings" onClick={mobile ? onCollapse : undefined}>
          <span className="ow-profile__avatar">TC</span>
          <span className="ow-profile__copy"><strong>本地工作区</strong><small>个人学习空间</small></span>
          <Settings2 size={15} />
        </Link>
        <div className="ow-sidebar__footrow">
          <span className="ow-sidebar__version">Cortex · local first</span>
          <ThemeToggle />
        </div>
      </div>
    </aside>
  )
}
