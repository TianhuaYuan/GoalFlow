import { type RefObject } from 'react'
import { useCallback, useEffect, useRef, useState } from 'react'

/* ---------- 自动吸底 + 用户滚动锁定 ----------
 * 精简自 lobe-chat src/hooks/useAutoScroll.ts（LobeHub Community License，纯逻辑无版权问题）：
 * rAF 双帧贴底；用户上滚（距底 > threshold）则停止自动吸底；
 * 流式结束（enabled true→false）时保留滚动位置不被 DOM 重渲染重置。 */

interface UseAutoScrollOptions {
  /** 触发自动滚动的依赖 */
  deps?: unknown[]
  /** 是否启用（如仅流式/执行中），@default true */
  enabled?: boolean
  /** 距底阈值 px，@default 20 */
  threshold?: number
}

interface UseAutoScrollReturn<T extends HTMLElement> {
  /** 绑定到 onScroll，检测用户上滚 */
  handleScroll: () => void
  /** 绑定到滚动容器 */
  ref: RefObject<T | null>
  /** 新内容开始时重置滚动锁定 */
  resetScrollLock: () => void
  /** 用户是否已滚离底部 */
  userHasScrolled: boolean
}

export function useAutoScroll<T extends HTMLElement = HTMLDivElement>(
  options: UseAutoScrollOptions = {},
): UseAutoScrollReturn<T> {
  const { deps = [], enabled = true, threshold = 20 } = options

  const ref = useRef<T | null>(null)
  const [userHasScrolled, setUserHasScrolled] = useState(false)
  const isAutoScrollingRef = useRef(false)
  const prevEnabledRef = useRef(enabled)

  const handleScroll = useCallback(() => {
    // 忽略自动滚动自身触发的 scroll 事件
    if (isAutoScrollingRef.current) return

    const container = ref.current
    if (!container) return

    const distanceToBottom =
      container.scrollHeight - container.scrollTop - container.clientHeight
    const isAtBottom = distanceToBottom < threshold

    // 用户上滚 → 停止自动吸底
    if (!isAtBottom) {
      setUserHasScrolled(true)
    }
  }, [threshold])

  const resetScrollLock = useCallback(() => {
    setUserHasScrolled(false)
  }, [])

  // 流式结束（enabled true→false）时保留滚动位置，防止 DOM 重渲染后重置
  useEffect(() => {
    const container = ref.current
    if (!container) return

    if (prevEnabledRef.current && !enabled) {
      const currentScrollTop = container.scrollTop
      isAutoScrollingRef.current = true
      requestAnimationFrame(() => {
        container.scrollTop = currentScrollTop
        requestAnimationFrame(() => {
          isAutoScrollingRef.current = false
        })
      })
    }

    prevEnabledRef.current = enabled
  }, [enabled])

  // 依赖变化时贴底（除非用户已上滚或禁用）
  useEffect(() => {
    if (!enabled || userHasScrolled) return

    const container = ref.current
    if (!container) return

    isAutoScrollingRef.current = true
    requestAnimationFrame(() => {
      container.scrollTop = container.scrollHeight
      requestAnimationFrame(() => {
        isAutoScrollingRef.current = false
      })
    })
  }, [enabled, userHasScrolled, ...deps])

  return { handleScroll, ref, resetScrollLock, userHasScrolled }
}
