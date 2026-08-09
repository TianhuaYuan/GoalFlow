import { GraduationCap } from 'lucide-react'
import { cn } from '../../lib/cn'

// 品牌标识：紧凑态（图标栏，仅方块）+ 完整态（方块 + 中英文标题）。
export function BrandMark({ compact = false }: { compact?: boolean }) {
  return (
    <div className={cn('flex items-center gap-2.5', compact && 'justify-center')}>
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary text-white shadow-sm">
        <GraduationCap size={20} strokeWidth={2} />
      </div>
      {!compact && (
        <div className="flex flex-col leading-tight">
          <span className="text-[15px] font-bold tracking-tight text-text">职业教练</span>
          <span className="text-[10px] font-medium uppercase tracking-wider text-muted">
            Career Coach
          </span>
        </div>
      )}
    </div>
  )
}
