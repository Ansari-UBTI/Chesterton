import type { LucideIcon } from 'lucide-react'
import type * as React from 'react'
import { cn } from '@/lib/utils'

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: React.ReactNode
  description?: React.ReactNode
  actions?: React.ReactNode
  eyebrow?: React.ReactNode
}) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1.5 text-xs font-medium uppercase tracking-wider text-muted">{eyebrow}</div>}
        <h1 className="text-[28px] font-semibold leading-tight tracking-tight">{title}</h1>
        {description && <p className="mt-1.5 max-w-2xl text-[15px] text-muted">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  )
}

/** Empty state: small inline-SVG illustration, one sentence, one next action. */
export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: {
  icon: LucideIcon
  title: string
  description?: React.ReactNode
  action?: React.ReactNode
  className?: string
}) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-surface/60 px-6 py-14 text-center',
        className,
      )}
    >
      <div className="relative mb-5">
        <svg aria-hidden viewBox="0 0 120 64" className="h-16 w-32">
          <path d="M10 52a50 50 0 0 1 100 0z" className="fill-brand-soft" />
          <g className="fill-border">
            <rect x="22" y="30" width="6" height="30" rx="1.5" />
            <rect x="57" y="24" width="6" height="36" rx="1.5" />
            <rect x="92" y="30" width="6" height="30" rx="1.5" />
            <rect x="12" y="44" width="96" height="4" rx="1.5" />
          </g>
        </svg>
        <span className="absolute -bottom-1 left-1/2 flex size-9 -translate-x-1/2 items-center justify-center rounded-full border border-border bg-surface shadow-soft">
          <Icon aria-hidden className="size-4 text-brand" />
        </span>
      </div>
      <h2 className="text-base font-semibold">{title}</h2>
      {description && <p className="mt-1 max-w-md text-sm text-muted">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}
