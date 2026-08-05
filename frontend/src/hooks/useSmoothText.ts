import { useEffect, useState } from 'react'

/* ---------- rAF 打字机平滑流式 ----------
 * 精简自 assistant-ui packages/react/src/utils/smooth/useSmooth.ts（MIT）：
 * requestAnimationFrame 驱动逐字符揭示，drainMs 均摊积压、maxCharIntervalMs
 * 限定最慢速率、maxCharsPerFrame 每帧上限；prefers-reduced-motion 自动禁用。
 * 去掉了 assistant-ui 的 MessagePartState/store 耦合，只留纯文本动画核心。 */

export interface SmoothTextOptions {
  /** 积压未揭示字符的目标揭示时间 ms（越大越平滑，@default 250） */
  drainMs?: number
  /** 相邻字符最长间隔 ms（@default 5） */
  maxCharIntervalMs?: number
  /** 每帧最大揭示字符数（@default Infinity） */
  maxCharsPerFrame?: number
  /** 提交到可见文本的最小间隔 ms，0 每帧提交（@default 0） */
  minCommitMs?: number
}

const DEFAULT_DRAIN_MS = 250
const DEFAULT_MAX_CHAR_INTERVAL_MS = 5

class TextStreamAnimator {
  private animationFrameId: number | null = null
  private lastUpdateTime: number = Date.now()
  lastCommitTime: number = 0

  targetText = ''
  drainMs = DEFAULT_DRAIN_MS
  maxCharIntervalMs = DEFAULT_MAX_CHAR_INTERVAL_MS
  maxCharsPerFrame = Infinity
  minCommitMs = 0

  currentText: string
  private setText: (t: string) => void

  constructor(currentText: string, setText: (t: string) => void) {
    this.currentText = currentText
    this.setText = setText
  }

  start() {
    if (this.animationFrameId !== null) return
    this.lastUpdateTime = Date.now()
    this.animate()
  }

  stop() {
    if (this.animationFrameId !== null) {
      cancelAnimationFrame(this.animationFrameId)
      this.animationFrameId = null
    }
  }

  private animate = () => {
    const currentTime = Date.now()
    const deltaTime = currentTime - this.lastUpdateTime
    let timeToConsume = deltaTime

    const remainingChars = this.targetText.length - this.currentText.length
    const baseTimePerChar = Math.min(
      this.maxCharIntervalMs,
      this.drainMs / remainingChars,
    )

    const frameLimit = Math.min(remainingChars, this.maxCharsPerFrame)
    let charsToAdd = 0
    while (timeToConsume >= baseTimePerChar && charsToAdd < frameLimit) {
      charsToAdd++
      timeToConsume -= baseTimePerChar
    }
    // 帧被上限截断时不把剩余时间留到下帧（否则下一帧会突发超上限）
    if (charsToAdd === frameLimit && frameLimit === this.maxCharsPerFrame) {
      timeToConsume = 0
    }

    if (charsToAdd !== remainingChars) {
      this.animationFrameId = requestAnimationFrame(this.animate)
    } else {
      this.animationFrameId = null
    }
    if (charsToAdd === 0) return

    this.currentText = this.targetText.slice(
      0,
      this.currentText.length + charsToAdd,
    )
    this.lastUpdateTime = currentTime - timeToConsume

    const isComplete = charsToAdd === remainingChars
    if (isComplete || currentTime - this.lastCommitTime >= this.minCommitMs) {
      this.lastCommitTime = currentTime
      this.setText(this.currentText)
    }
  }
}

const positiveOr = (v: number | undefined, fallback: number): number =>
  v !== undefined && v > 0 ? v : fallback

function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () =>
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const onChange = () => setReduced(mq.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])
  return reduced
}

/**
 * 对流入文本做 rAF 打字机平滑，返回已揭示前缀。
 * 流中断/换内容时自动重置光标；reduced-motion 下直接返回全文。
 */
export function useSmoothText(
  text: string,
  smooth: boolean | SmoothTextOptions = true,
): string {
  const reduceMotion = usePrefersReducedMotion()
  const options =
    typeof smooth === 'object' && smooth !== null ? smooth : undefined
  const enabled = smooth !== false && smooth !== null && !reduceMotion
  const drainMs = positiveOr(options?.drainMs, DEFAULT_DRAIN_MS)
  const maxCharIntervalMs = positiveOr(
    options?.maxCharIntervalMs,
    DEFAULT_MAX_CHAR_INTERVAL_MS,
  )
  const maxCharsPerFrame = positiveOr(options?.maxCharsPerFrame, Infinity)
  const minCommitMs = positiveOr(options?.minCommitMs, 0)

  const [displayedText, setDisplayedText] = useState('')
  const [animator] = useState(
    () => new TextStreamAnimator(displayedText, setDisplayedText),
  )

  useEffect(() => {
    animator.drainMs = drainMs
    animator.maxCharIntervalMs = maxCharIntervalMs
    animator.maxCharsPerFrame = maxCharsPerFrame
    animator.minCommitMs = minCommitMs
  }, [animator, drainMs, maxCharIntervalMs, maxCharsPerFrame, minCommitMs])

  useEffect(() => {
    if (!enabled) {
      animator.stop()
      return
    }
    // 不连续：换流/文本断链 → 重置光标重新揭示
    if (!text.startsWith(animator.targetText)) {
      animator.currentText = ''
      animator.targetText = text
      animator.lastCommitTime = 0
      animator.start()
      return
    }
    animator.targetText = text
    animator.start()
  }, [animator, enabled, text])

  useEffect(() => () => animator.stop(), [animator])

  return enabled ? displayedText : text
}
