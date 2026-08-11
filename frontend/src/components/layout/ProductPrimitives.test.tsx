import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { EmptyState, MetricStrip } from './ProductPrimitives'

describe('product primitives', () => {
  it('explains empty states with an action', () => {
    render(<EmptyState title="没有任务" description="创建第一项行动" action={<button>创建任务</button>} />)
    expect(screen.getByRole('status')).toHaveTextContent('创建第一项行动')
    expect(screen.getByRole('button', { name: '创建任务' })).toBeVisible()
  })

  it('renders metric labels and values', () => {
    render(<MetricStrip items={[{ label: '已完成', value: 3, detail: '本周' }]} />)
    expect(screen.getByText('已完成')).toBeVisible()
    expect(screen.getByText('3')).toBeVisible()
  })
})
