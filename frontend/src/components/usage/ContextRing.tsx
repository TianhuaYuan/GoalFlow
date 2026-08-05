import { memo } from 'react'

/* ---------- context-ring（token 用量圆环） ----------
 * 精简自 hermes-webui static/ui.js _syncCtxIndicator（MIT）：
 * SVG 双圆环（r=9.75，周长 ≈61.26），stroke-dashoffset 动画揭示用量百分比，
 * >50% 起 warn / >75% 起 danger 阈值变色，中央显示百分比。
 * 口径继承 hermes #1436：用"当次 prompt tokens"而非累计 input_tokens（跨轮 >100%）。 */

const R = 9.75
const CIRC = 2 * Math.PI * R // ≈ 61.26

interface ContextRingProps {
  /** 0-100 用量百分比 */
  percent: number
  /** 中央文字，缺省显示 `${pct}%` */
  label?: string
  /** 提示行（如 "预算已用"） */
  hint?: string
  warnAt?: number
  dangerAt?: number
}

function ringColor(pct: number, warnAt: number, dangerAt: number): string {
  if (pct >= dangerAt) return 'var(--danger)'
  if (pct >= warnAt) return 'var(--warning)'
  return 'var(--primary)'
}

export const ContextRing = memo(function ContextRing({
  percent,
  label,
  hint,
  warnAt = 50,
  dangerAt = 75,
}: ContextRingProps) {
  const pct = Math.max(0, Math.min(100, Math.round(percent)))
  const color = ringColor(pct, warnAt, dangerAt)
  const strokeDashoffset = CIRC * (1 - pct / 100)
  const levelClass = pct > dangerAt ? 'ctxring--high' : pct > warnAt ? 'ctxring--mid' : ''

  return (
    <div className={`ctxring ${levelClass}`}>
      <svg viewBox="0 0 24 24" className="ctxring__svg">
        <circle className="ctxring__track" cx="12" cy="12" r={R} />
        <circle
          className="ctxring__value"
          cx="12"
          cy="12"
          r={R}
          style={{ stroke: color, strokeDasharray: CIRC, strokeDashoffset }}
        />
      </svg>
      <div className="ctxring__center">{label ?? `${pct}%`}</div>
      {hint && <div className="ctxring__hint">{hint}</div>}
    </div>
  )
})
