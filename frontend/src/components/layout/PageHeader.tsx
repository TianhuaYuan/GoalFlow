import type { ReactNode } from 'react'

interface PageHeaderProps {
  eyebrow: string
  title: string
  description: string
  actions?: ReactNode
  meta?: ReactNode
}

export function PageHeader({ eyebrow, title, description, actions, meta }: PageHeaderProps) {
  return (
    <header className="product-page__header">
      <div className="product-page__heading">
        <span className="ow-eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {(actions || meta) && (
        <div className="product-page__actions">
          {meta && <div className="product-page__meta">{meta}</div>}
          {actions}
        </div>
      )}
    </header>
  )
}
