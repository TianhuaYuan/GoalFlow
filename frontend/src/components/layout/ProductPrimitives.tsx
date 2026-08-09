import type { ReactNode } from 'react'
import { ArrowUpRight, Check, Info, LoaderCircle, RefreshCw } from 'lucide-react'

export function Section({ title, eyebrow, description, action, children, className = '' }: {
  title: string
  eyebrow?: string
  description?: string
  action?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`product-section ${className}`}>
      <div className="product-section__head">
        <div>
          {eyebrow && <span className="ow-eyebrow">{eyebrow}</span>}
          <h2>{title}</h2>
          {description && <p>{description}</p>}
        </div>
        {action && <div className="product-section__action">{action}</div>}
      </div>
      {children}
    </section>
  )
}

export function MetricStrip({ items }: { items: { label: string; value: ReactNode; detail?: string }[] }) {
  return <div className="product-metrics" aria-label="页面摘要指标">
    {items.map((item) => <div className="product-metric" key={item.label}><span>{item.label}</span><strong>{item.value}</strong>{item.detail && <small>{item.detail}</small>}</div>)}
  </div>
}

export function EmptyState({ title, description, action, icon = <Info size={18} /> }: { title: string; description: string; action?: ReactNode; icon?: ReactNode }) {
  return <div className="product-empty" role="status"><div className="product-empty__icon">{icon}</div><h3>{title}</h3><p>{description}</p>{action}</div>
}

export function LoadingState({ label = '正在加载' }: { label?: string }) {
  return <div className="product-loading" role="status" aria-live="polite"><LoaderCircle size={16} className="product-loading__spin" />{label}</div>
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="product-error" role="alert"><Info size={16} /><span>{message}</span>{onRetry && <button className="btn btn--sm btn--ghost" onClick={onRetry}><RefreshCw size={13} />重试</button>}</div>
}

export function LinkAction({ children, href }: { children: ReactNode; href: string }) {
  return <a className="product-link-action" href={href}>{children}<ArrowUpRight size={14} /></a>
}

export function CheckMark({ checked }: { checked: boolean }) {
  return <span className={`product-check${checked ? ' product-check--on' : ''}`} aria-hidden="true">{checked && <Check size={13} />}</span>
}
