import {
  FeatherIcon,
  HourglassIcon,
  ShieldIcon,
  TriangleAlertIcon,
  UserXIcon,
} from 'lucide-react'
import { Avatar } from '@/components/ui/avatar'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { DisplayStatus, PersonRef, Tier } from '@/lib/api'
import { countdownLabel, daysBetween } from '@/lib/format'
import { cn } from '@/lib/utils'
import { STATUS_META, tone } from './status-meta'

const pill = 'inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium [&_svg]:size-3.5'

export function StatusPill({ status, className }: { status: DisplayStatus; className?: string }) {
  const meta = STATUS_META[status]
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className={cn(pill, className)} style={tone(meta.color)} data-status={status}>
          <meta.icon aria-hidden />
          {meta.label}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{meta.hint}</TooltipContent>
    </Tooltip>
  )
}

/** '13 days left' / 'Expires today' / 'Overdue by 2 days'. Hidden for rules no longer in force. */
export function CountdownChip({
  today,
  expiry,
  status,
  className,
}: {
  today: string
  expiry: string
  status?: DisplayStatus
  className?: string
}) {
  if (status === 'lapsed' || status === 'retired') return null
  const days = daysBetween(today, expiry)
  const color =
    status === 'escalated'
      ? 'var(--status-escalated)'
      : days < 0
        ? 'var(--status-overdue)'
        : days <= 14
          ? 'var(--status-expiring)'
          : 'var(--muted)'
  const label =
    status === 'escalated' && days < 0
      ? `Expired ${-days} day${days === -1 ? '' : 's'} ago`
      : countdownLabel(today, expiry)
  return (
    <span className={cn(pill, 'num', className)} style={tone(color)}>
      <HourglassIcon aria-hidden />
      {label}
    </span>
  )
}

export function TierBadge({ tier }: { tier: Tier }) {
  if (tier === 'critical')
    return (
      <span className={cn(pill, 'border-status-escalated/50 text-status-escalated')}>
        <ShieldIcon aria-hidden /> Critical
      </span>
    )
  if (tier === 'light')
    return (
      <span className={cn(pill, 'border-border text-muted')}>
        <FeatherIcon aria-hidden /> Light
      </span>
    )
  return <span className={cn(pill, 'border-border text-muted')}>Standard</span>
}

const FACTOR_COPY: Record<string, string> = {
  flood_zone: 'flood',
  occupancy: 'server rooms',
  sprinklers: 'sprinklers',
}

export function DoubleChargeBadge({ factor, compact = false }: { factor: string | null; compact?: boolean }) {
  const what = factor ? (FACTOR_COPY[factor] ?? factor.replace(/_/g, ' ')) : 'this risk'
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} className={pill} style={tone('var(--status-expiring)')}>
          <TriangleAlertIcon aria-hidden />
          {compact ? 'Double charge' : `Model already prices ${what}`}
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">
        Double charging: this rule loads a risk the GLM pricing model already prices ({factor ?? 'unknown factor'}).
      </TooltipContent>
    </Tooltip>
  )
}

export function OrphanBadge() {
  return (
    <span className={pill} style={tone('var(--status-orphan)')}>
      <UserXIcon aria-hidden /> Owner left
    </span>
  )
}

export function OwnerChip({ person, size = 'sm' }: { person: PersonRef; size?: 'sm' | 'md' }) {
  const left = person.status === 'left'
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <Avatar name={person.name} left={left} className={size === 'sm' ? 'size-6 text-[10px]' : undefined} />
      <span className="min-w-0 truncate text-sm">
        <span className={cn(left && 'text-muted line-through decoration-status-escalated/50')}>{person.name}</span>
        {left && (
          <span className="ml-1.5 rounded bg-status-escalated/10 px-1 text-[11px] font-medium text-status-escalated">
            Left
          </span>
        )}
      </span>
    </span>
  )
}

export function RuleId({ id, className }: { id: string; className?: string }) {
  return <span className={cn('font-mono text-[12px] font-medium tracking-tight text-muted', className)}>{id}</span>
}
