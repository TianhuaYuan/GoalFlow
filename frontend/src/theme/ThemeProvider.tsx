import {
  createContext,
  useContext,
  useEffect,
  useState,
  useCallback,
  type ReactNode,
} from 'react'

export type Theme = 'system' | 'light' | 'dark' | 'oled'

type ThemeContextValue = {
  theme: Theme
  resolved: 'light' | 'dark'
  setTheme: (t: Theme) => void
}

const ThemeContext = createContext<ThemeContextValue | null>(null)

const STORAGE_KEY = 'cortex-theme'

function getSystemPreference(): 'light' | 'dark' {
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function applyTheme(theme: Theme) {
  const root = document.documentElement
  const system = getSystemPreference()
  root.classList.remove('light', 'dark', 'oled')
  let resolved: 'light' | 'dark'
  if (theme === 'system') {
    resolved = system
    root.classList.add(system)
  } else if (theme === 'light') {
    resolved = 'light'
    root.classList.add('light')
  } else if (theme === 'dark') {
    resolved = 'dark'
    root.classList.add('dark')
  } else {
    resolved = 'dark'
    root.classList.add('dark', 'oled')
  }
  root.style.colorScheme = resolved
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta) meta.setAttribute('content', resolved === 'dark' ? '#0d0d0d' : '#ffffff')
  // 通知依赖 CSS 变量的运行时（如 recharts 色板）重新解析
  window.dispatchEvent(new Event('cortex-theme-change'))
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => {
    const stored = localStorage.getItem(STORAGE_KEY) as Theme | null
    return stored ?? 'system'
  })
  const [resolved, setResolved] = useState<'light' | 'dark'>(() => getSystemPreference())

  useEffect(() => {
    setResolved(getSystemPreference())
    applyTheme(theme)
  }, [theme])

  // system 模式下跟随系统配色变化实时切换
  useEffect(() => {
    if (theme !== 'system') return
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const handler = () => {
      setResolved(mq.matches ? 'dark' : 'light')
      applyTheme('system')
    }
    mq.addEventListener('change', handler)
    return () => mq.removeEventListener('change', handler)
  }, [theme])

  const setTheme = useCallback((t: Theme) => {
    localStorage.setItem(STORAGE_KEY, t)
    setThemeState(t)
  }, [])

  return (
    <ThemeContext.Provider value={{ theme, resolved, setTheme }}>{children}</ThemeContext.Provider>
  )
}

export function useTheme() {
  const ctx = useContext(ThemeContext)
  if (!ctx) throw new Error('useTheme must be used within ThemeProvider')
  return ctx
}
