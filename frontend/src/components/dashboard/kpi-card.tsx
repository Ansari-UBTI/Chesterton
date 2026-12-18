import type { LucideIcon } from 'lucide-react'
import type * as React from 'react'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { cn } from '@/lib/utils'

export function KpiCard({
  label,
  value,
  icon: Icon,
  hint,
  sub,
  hero = false,
  accent,
  className,
}: {
  label: string
  value: React.ReactNode
  icon: LucideIcon
  hint: string
  sub?: React.ReactNode
  hero?: boolean
  accent?: string
  className?: string
}) {
  return (
    <Card className={cn('relative overflow-hidden p-5', className)}>
      {hero && <div aria-hidden className="absolute inset-x-0 top-0 h-1 bg-sunset" />}
      <div className="flex items-start justify-between gap-3">
        <Tooltip>
          <TooltipTrigger asChild>
            <p tabIndex={0} className="cursor-help text-sm text-muted underline decoration-dotted decoration-border underline-offset-4">
              {label}
            </p>
          </TooltipTrigger>
          <TooltipContent className="max-w-64">{hint}</TooltipContent>
        </Tooltip>
        <span
          className="flex size-8 shrink-0 items-center justify-center rounded-lg"
          style={{
            color: accent ?? 'var(--brand)',
            background: `color-mix(in oklab, ${accent ?? 'var(--brand)'} 12%, transparent)`,
          }}
        >
          <Icon aria-hidden className="size-4" />
        </span>
      </div>
      <p className={cn('num mt-2 text-[28px] font-semibold leading-none tracking-tight', hero && 'text-sunset')}>{value}</p>
      {sub && <p className="mt-2 text-xs text-muted">{sub}</p>}
    </Card>
  )
}

export function KpiSkeleton() {
  return (
    <Card className="p-5">
      <Skeleton className="h-4 w-24" />
      <Skeleton className="mt-3 h-7 w-16" />
      <Skeleton className="mt-3 h-3 w-28" />
    </Card>
  )
}

/** Semicircle gauge (campus accumulation vs limit). */
export function Gauge({ percent, label }: { percent: number; label: string }) {
  const p = Math.max(0, Math.min(100, percent))
  const r = 80
  const circumference = Math.PI * r
  const color = p >= 90 ? 'var(--status-escalated)' : p >= 75 ? 'var(--status-expiring)' : 'var(--status-active)'
  return (
    <svg viewBox="0 0 200 116" role="img" aria-label={`${label}: ${p.toFixed(1)}%`} className="mx-auto w-full max-w-60">
      <path d="M20 100 A80 80 0 0 1 180 100" fill="none" stroke="var(--surface-2)" strokeWidth="16" strokeLinecap="round" />
      <path
        d="M20 100 A80 80 0 0 1 180 100"
        fill="none"
        stroke={color}
        strokeWidth="16"
        strokeLinecap="round"
        strokeDasharray={`${(p / 100) * circumference} ${circumference}`}
        className="transition-[stroke-dasharray] duration-700"
      />
      <text x="100" y="92" textAnchor="middle" className="num fill-[var(--ink)] text-[26px] font-semibold">
        {p.toFixed(1)}%
      </text>
      <text x="100" y="112" textAnchor="middle" className="fill-[var(--muted)] text-[11px]">
        {label}
      </text>
    </svg>
  )
}
