import { memo, useEffect, useRef, useState } from 'react'

/* ---------- 数字滚动动画 ----------
 * 精简自 lobe-chat packages/shared-tool-ui/src/components/AnimatedNumber.tsx
 * （LobeHub Community License，纯 rAF + easeOutCubic 算法无版权问题）：
 * 值变化时 requestAnimationFrame 从旧值滚动到新值，首次挂载直接落定。 */

interface AnimatedNumberProps {
  /** 动画时长 ms，@default 500 */
  duration?: number
  /** 自定义渲染（可显示小数/自定义格式），缺省取整 + toLocaleString */
  formatter?: (value: number) => string
  value: number
}

export const AnimatedNumber = memo<AnimatedNumberProps>(
  ({ value, duration = 500, formatter }) => {
    const [displayValue, setDisplayValue] = useState(value)
    const frameRef = useRef<number | undefined>(undefined)
    const startTimeRef = useRef<number | undefined>(undefined)
    const startValueRef = useRef(value)

    useEffect(() => {
      const startValue = startValueRef.current
      const diff = value - startValue

      if (diff === 0) return

      const animate = (currentTime: number) => {
        if (!startTimeRef.current) {
          startTimeRef.current = currentTime
        }

        const elapsed = currentTime - startTimeRef.current
        const progress = Math.min(elapsed / duration, 1)

        // easeOutCubic
        const easeProgress = 1 - (1 - progress) ** 3
        const current = startValue + diff * easeProgress

        setDisplayValue(current)

        if (progress < 1) {
          frameRef.current = requestAnimationFrame(animate)
        } else {
          startValueRef.current = value
          startTimeRef.current = undefined
        }
      }

      frameRef.current = requestAnimationFrame(animate)

      return () => {
        if (frameRef.current !== undefined) {
          cancelAnimationFrame(frameRef.current)
        }
      }
    }, [value, duration])

    return formatter
      ? formatter(displayValue)
      : Math.round(displayValue).toLocaleString()
  },
)

AnimatedNumber.displayName = 'AnimatedNumber'
