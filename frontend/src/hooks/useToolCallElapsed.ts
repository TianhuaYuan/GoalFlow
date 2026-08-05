import { useEffect, useState } from 'react'

/* ---------- 工具调用耗时计时 ----------
 * 精简自 assistant-ui packages/react/src/hooks/useToolCallElapsed.ts（MIT）：
 * 运行中每秒 tick 更新当前耗时；结束后返回固定耗时。 */

interface UseToolCallElapsedOptions {
  /** 调用开始时间戳（ms） */
  startedAt?: number | null
  /** 是否仍在运行 */
  running?: boolean
  /** 结束时间戳（ms），缺省表示未知 */
  completedAt?: number | null
}

/** 返回调用已耗时 ms；无计时数据返回 undefined。 */
export function useToolCallElapsed({
  startedAt,
  running = false,
  completedAt,
}: UseToolCallElapsedOptions): number | undefined {
  const isRunning = running && startedAt != null && completedAt == null
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (!isRunning) return
    setNow(Date.now())
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [isRunning])

  if (startedAt == null) return undefined
  if (completedAt != null) return Math.max(0, completedAt - startedAt)
  if (!isRunning) return undefined
  return Math.max(0, now - startedAt)
}
