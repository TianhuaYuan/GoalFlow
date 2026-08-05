import { memo } from 'react'

/* ---------- token 分类进度条 ----------
 * 精简自 lobe-chat features/.../UsageDetail/TokenProgress.tsx
 * （LobeHub Community License，布局/逻辑纯搬）：多段色条 + 分类明细行。
 * Flexbox → div，antd token → CSS var。 */

export interface TokenProgressItem {
  color: string
  id: string
  title: string
  value: number
}

interface TokenProgressProps {
  data: TokenProgressItem[]
  showIcon?: boolean
}

const formatValue = (v: number) => {
  if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`
  return String(v)
}

export const TokenProgress = memo<TokenProgressProps>(
  ({ data, showIcon = false }) => {
    const total = data.reduce((acc, item) => acc + item.value, 0)

    return (
      <div className="tokprog">
        <div className="tokprog__bar">
          {data.map((item) => (
            <div
              key={item.id}
              className="tokprog__seg"
              style={{ background: item.color, flexGrow: item.value }}
            />
          ))}
        </div>
        <div className="tokprog__rows">
          {data.map((item) => (
            <div key={item.id} className="tokprog__row">
              <span className="tokprog__row-left">
                {showIcon && (
                  <span
                    className="tokprog__dot"
                    style={{ background: item.color }}
                  />
                )}
                <span className="tokprog__title">{item.title}</span>
              </span>
              <span className="tokprog__value">{formatValue(item.value)}</span>
            </div>
          ))}
        </div>
        {total === 0 && (
          <div className="tokprog__empty">暂无分类用量</div>
        )}
      </div>
    )
  },
)

TokenProgress.displayName = 'TokenProgress'
