import { useEffect, useState } from 'react'

// 读取 CSS 变量（主题令牌）的解析值。recharts 等 SVG 属性不解析 var()，
// 故在运行时读取并随主题切换重新解析。ThemeProvider 在切换主题后会派发
// 'cortex-theme-change' 事件，本 hook 监听该事件刷新。
export function useCssVar(name: string): string {
  const read = () =>
    typeof window === 'undefined'
      ? ''
      : getComputedStyle(document.documentElement).getPropertyValue(name).trim()

  const [value, setValue] = useState(read)

  useEffect(() => {
    const update = () => setValue(read())
    window.addEventListener('cortex-theme-change', update)
    return () => window.removeEventListener('cortex-theme-change', update)
  }, [name])

  return value
}
