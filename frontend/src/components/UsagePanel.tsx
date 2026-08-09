import { useEffect, useMemo, useState } from 'react'
import type { CSSProperties } from 'react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  PolarAngleAxis,
  RadialBar,
  RadialBarChart,
  ResponsiveContainer,
  Tooltip,
  Treemap,
  XAxis,
  YAxis,
} from 'recharts'
import type { TreemapNode } from 'recharts'
import { api } from '../api'
import { useCssVar } from '../theme/useCssVar'
import type { UsageRecord, UsageSummary } from '../types'
import { AnimatedNumber } from './usage/AnimatedNumber'
import { ContextRing } from './usage/ContextRing'
import { TokenProgress } from './usage/TokenProgress'

const TOOLTIP_STYLE: CSSProperties = {
  background: 'var(--surface-2)',
  border: '1px solid var(--border-strong)',
  borderRadius: 8,
  fontSize: 12,
  color: 'var(--text)',
}

/* Treemap 默认内容：根（depth 0）透明底不描边；叶子按色板着色 + 主题名。
   设计自 recharts 内置 content（规避根节点白描边与主题冲突）。 */
interface TreemapCellProps extends TreemapNode {
  colors: string[]
  textColor: string
}
function TreemapCell(props: TreemapCellProps) {
  const { x, y, width, height, depth, index, name, children, colors, textColor } = props
  if (depth === 0) {
    return <rect x={x} y={y} width={width} height={height} fill="transparent" stroke="none" />
  }
  const color = colors[index % colors.length] ?? '#9ca3af'
  const showLabel = !children && width > 46 && height > 22
  return (
    <g>
      <rect
        x={x}
        y={y}
        width={width}
        height={height}
        rx={4}
        fill={color}
        fillOpacity={0.85}
        stroke="var(--border)"
        strokeWidth={1}
      />
      {showLabel && (
        <text
          x={x + 8}
          y={y + height / 2 + 4}
          fontSize={12}
          fontWeight={600}
          fill={textColor}
          style={{ pointerEvents: 'none' }}
        >
          {name}
        </text>
      )}
    </g>
  )
}

interface Props {
  usage: UsageSummary
}

export default function UsagePanel({ usage }: Props) {
  const [records, setRecords] = useState<UsageRecord[]>([])

  // 图表色板：recharts 的 fill/stroke 为 SVG 属性，不解析 var()，故运行时读取主题令牌
  const c1 = useCssVar('--chart-1')
  const c2 = useCssVar('--chart-2')
  const c3 = useCssVar('--chart-3')
  const c4 = useCssVar('--chart-4')
  const c5 = useCssVar('--chart-5')
  const c6 = useCssVar('--chart-6')
  const c7 = useCssVar('--chart-7')
  const USAGE_COLORS = [c1, c2, c3, c4, c5, c6, c7]
  const textColor = useCssVar('--text')
  const dangerC = useCssVar('--danger')
  const warningC = useCssVar('--warning')
  const primaryC = useCssVar('--primary')

  useEffect(() => {
    api
      .get<{ records: UsageRecord[] }>('/usage/records?limit=500')
      .then((r) => setRecords(r.records))
      .catch(() => {})
  }, [])

  /* 趋势：按天聚合，按 feature 堆叠（/api/usage/records 时间序列） */
  const trendData = useMemo(() => {
    const byDay = new Map<string, Record<string, number | string>>()
    for (const r of records) {
      if (!r.created_at) continue
      const day = r.created_at.slice(0, 10)
      const row = byDay.get(day) ?? { day: day.slice(5) }
      row[r.feature] = ((row[r.feature] as number | undefined) ?? 0) + r.total_tokens
      byDay.set(day, row)
    }
    return [...byDay.values()].sort((a, b) => String(a.day).localeCompare(String(b.day)))
  }, [records])

  const featureKeys = useMemo(() => {
    const totals = new Map<string, number>()
    for (const row of trendData) {
      for (const [k, v] of Object.entries(row)) {
        if (k === 'day') continue
        if (typeof v === 'number' && v > 0) totals.set(k, (totals.get(k) ?? 0) + v)
      }
    }
    return [...totals.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k]) => k)
  }, [trendData])

  const usedPct = usage.budget_used_percent

  return (
    <>
      <div className="page__head">
        <h3>token 用量（透明）</h3>
        {usage.alert && <span className="badge badge--warn">已达预算 80%，注意用量</span>}
      </div>

      <div className="usage-grid">
        <div>
          <div className="card__label" style={{ marginBottom: 8 }}>
            功能占比
          </div>
          <div style={{ height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <Treemap
                data={usage.by_feature}
                dataKey="total_tokens"
                nameKey="feature"
                content={(props) => <TreemapCell {...props} colors={USAGE_COLORS} textColor={textColor} />}
                isAnimationActive={false}
              />
            </ResponsiveContainer>
          </div>
          {/* 分类 token 进度条（精简自 lobe-chat TokenProgress） */}
          <TokenProgress
            data={usage.by_feature.map((f, i) => ({
              id: f.feature,
              title: f.feature,
              value: f.total_tokens,
              color: USAGE_COLORS[i % USAGE_COLORS.length],
            }))}
            showIcon
          />
          <div className="usage-legend">
            {usage.by_feature.map((f, i) => (
              <span key={f.feature} className="usage-legend__item">
                <span className="usage-legend__dot" style={{ background: USAGE_COLORS[i % USAGE_COLORS.length] }} />
                {f.feature} · {f.percentage}%
              </span>
            ))}
          </div>
        </div>

        <div>
          <div className="card__label" style={{ marginBottom: 8 }}>
            预算用量
          </div>
          {usage.budget > 0 ? (
            <>
              {/* context-ring + 数字滚动（精简自 hermes-webui _syncCtxIndicator / lobe-chat AnimatedNumber） */}
              <div className="usage-ring-row">
                <ContextRing percent={usedPct} hint="预算已用" />
                <div className="usage-ring-stat">
                  <div className="usage-ring-stat__value">
                    <AnimatedNumber value={usage.total_tokens} /> tokens
                  </div>
                  <div className="muted">
                    预算 <AnimatedNumber value={usage.budget} /> · {usedPct.toFixed(1)}%
                  </div>
                </div>
              </div>
              <div className="usage-gauge">
                <ResponsiveContainer width="100%" height={170}>
                  <RadialBarChart
                    data={[{ name: '预算已用', value: usedPct }]}
                    startAngle={180}
                    endAngle={0}
                    innerRadius="76%"
                    outerRadius="100%"
                    cx="50%"
                    cy="50%"
                  >
                    <PolarAngleAxis type="number" domain={[0, 100]} tick={false} />
                    <RadialBar dataKey="value" cornerRadius={8} background={{ fill: 'var(--surface-2)' }}>
                      <Cell
                        fill={usedPct >= 90 ? dangerC : usedPct >= 80 ? warningC : primaryC}
                      />
                    </RadialBar>
                  </RadialBarChart>
                </ResponsiveContainer>
                <div className="usage-gauge__center">
                  <div className="usage-gauge__value">{usedPct.toFixed(1)}%</div>
                  <div className="usage-gauge__label">预算已用</div>
                </div>
              </div>
              <div className="muted" style={{ fontSize: 12, textAlign: 'center' }}>
                预算 {usage.budget.toLocaleString()} tokens · 已用 {usage.total_tokens.toLocaleString()}
              </div>
            </>
          ) : (
            <div className="muted" style={{ padding: '44px 0', textAlign: 'center' }}>
              未设置 token 预算，不显示用量预警
            </div>
          )}
        </div>
      </div>

      <div style={{ marginTop: 18 }}>
        <div className="card__label" style={{ marginBottom: 8 }}>
          用量趋势（近 {records.length} 条记录，按天堆叠）
        </div>
        {trendData.length === 0 ? (
          <div className="muted" style={{ padding: 24, textAlign: 'center' }}>
            暂无时间序列数据
          </div>
        ) : (
          <div style={{ height: 220 }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis
                  dataKey="day"
                  tick={{ fontSize: 11, fill: 'var(--muted)' }}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: 'var(--muted)' }}
                  tickLine={false}
                  axisLine={false}
                  width={46}
                />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                {featureKeys.map((f, i) => (
                  <Area
                    key={f}
                    type="monotone"
                    dataKey={f}
                    name={f}
                    stackId="1"
                    stroke={USAGE_COLORS[i % USAGE_COLORS.length]}
                    fill={USAGE_COLORS[i % USAGE_COLORS.length]}
                    fillOpacity={0.55}
                  />
                ))}
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </>
  )
}
