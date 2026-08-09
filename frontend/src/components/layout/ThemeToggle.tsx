import { Monitor, Moon, Smartphone, Sun, Check } from 'lucide-react'
import {
  Dropdown,
  DropdownTrigger,
  DropdownContent,
  DropdownItem,
} from '../ui/Dropdown'
import { useTheme, type Theme } from '../../theme/ThemeProvider'

const OPTIONS: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: 'system', label: '跟随系统', icon: Monitor },
  { value: 'light', label: '浅色', icon: Sun },
  { value: 'dark', label: '深色', icon: Moon },
  { value: 'oled', label: 'OLED 纯黑', icon: Smartphone },
]

// 主题切换：图标栏底部的下拉菜单，选择 system/light/dark/oled。
export function ThemeToggle() {
  const { theme, setTheme } = useTheme()
  const current = OPTIONS.find((o) => o.value === theme) ?? OPTIONS[0]
  const CurrentIcon = current.icon

  return (
    <Dropdown>
      <DropdownTrigger asChild>
        <button
          className="flex h-10 w-10 items-center justify-center rounded-xl text-muted transition-colors hover:bg-surface-2 hover:text-text"
          aria-label="切换主题"
          title={`主题：${current.label}`}
        >
          <CurrentIcon size={19} strokeWidth={1.9} />
        </button>
      </DropdownTrigger>
      <DropdownContent align="end" side="top">
        {OPTIONS.map((o) => {
          const Icon = o.icon
          return (
            <DropdownItem key={o.value} onSelect={() => setTheme(o.value)}>
              <Icon size={16} strokeWidth={1.9} className="text-muted" />
              <span className="flex-1">{o.label}</span>
              {theme === o.value && <Check size={15} className="text-primary" />}
            </DropdownItem>
          )
        })}
      </DropdownContent>
    </Dropdown>
  )
}
