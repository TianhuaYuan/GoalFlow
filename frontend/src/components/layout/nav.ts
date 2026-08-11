import {
  BarChart3,
  BookOpen,
  Download,
  FileQuestion,
  MessageCircleQuestion,
  Lightbulb,
  ListTodo,
  MessageSquare,
  Network,
  RefreshCw,
  Route,
  Settings,
  Sparkles,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}

export interface NavGroup {
  label: string
  items: NavItem[]
}

export const NAV_GROUPS: NavGroup[] = [
  {
    label: '工作区',
    items: [
      { to: '/', label: '聊天', icon: MessageSquare, end: true },
      { to: '/agent', label: '运行记录', icon: Sparkles },
      { to: '/dashboard', label: '学习概览', icon: BarChart3 },
      { to: '/roadmap', label: '学习路线', icon: Route },
      { to: '/tasks', label: '今日任务', icon: ListTodo },
      { to: '/interview', label: '模拟面试', icon: MessageCircleQuestion },
    ],
  },
  {
    label: '学习工具',
    items: [
      { to: '/quiz', label: '自测', icon: FileQuestion },
      { to: '/revision', label: '复习队列', icon: RefreshCw },
      { to: '/feynman', label: '费曼讲解', icon: Lightbulb },
      { to: '/materials', label: '知识库', icon: BookOpen },
    ],
  },
  {
    label: '观察与设置',
    items: [
      { to: '/skills', label: '技能图谱', icon: Network },
      { to: '/insights', label: '认知洞察', icon: BarChart3 },
      { to: '/export', label: '数据导出', icon: Download },
      { to: '/settings', label: '设置', icon: Settings },
    ],
  },
]

export const NAV = NAV_GROUPS.flatMap((group) => group.items)
