import { Orbit } from 'lucide-react'

export function BrandMark({ compact = false }: { compact?: boolean }) {
  return (
    <div className="ow-brand">
      <span className="ow-brand__mark"><Orbit size={20} strokeWidth={2.2} /></span>
      {!compact && <span className="ow-brand__copy"><strong>Cortex</strong><small>学习教练</small></span>}
    </div>
  )
}
