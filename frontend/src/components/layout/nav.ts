import {
  LayoutDashboard,
  Sparkles,
  Route,
  ListTodo,
  FileQuestion,
  RefreshCw,
  Lightbulb,
  BookOpen,
  Network,
  BarChart3,
  Download,
  Settings,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}

// 主导航：12 个功能页。图标栏与可拖拽侧栏共用此配置，保证两处状态一致。
export const NAV: NavItem[] = [
  { to: '/', label: '概览', icon: LayoutDashboard, end: true },
  { to: '/agent', label: 'Agent', icon: Sparkles },
  { to: '/roadmap', label: '路线', icon: Route },
  { to: '/tasks', label: '任务', icon: ListTodo },
  { to: '/quiz', label: '自测', icon: FileQuestion },
  { to: '/revision', label: '复习', icon: RefreshCw },
  { to: '/feynman', label: '费曼', icon: Lightbulb },
  { to: '/materials', label: '知识库', icon: BookOpen },
  { to: '/skills', label: '图谱', icon: Network },
  { to: '/insights', label: '洞察', icon: BarChart3 },
  { to: '/export', label: '导出', icon: Download },
  { to: '/settings', label: '设置', icon: Settings },
]
