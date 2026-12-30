import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  description?: string
  trailing?: ReactNode
}

export function PageHeader({ title, description, trailing }: PageHeaderProps) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {trailing && <div className="page-header-trailing">{trailing}</div>}
    </header>
  )
}
