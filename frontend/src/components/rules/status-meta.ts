import {
  AlarmClockIcon,
  ArchiveIcon,
  CheckCircle2Icon,
  CircleSlashIcon,
  HourglassIcon,
  type LucideIcon,
  RefreshCwIcon,
  RotateCcwIcon,
  ShieldAlertIcon,
  UserXIcon,
} from 'lucide-react'
import type * as React from 'react'
import type { DisplayStatus } from '@/lib/api'

interface StatusMeta {
  label: string
  icon: LucideIcon
  color: string
  hint: string
}

export const STATUS_META: Record<DisplayStatus, StatusMeta> = {
  active: { label: 'Active', icon: CheckCircle2Icon, color: 'var(--status-active)', hint: 'In force, more than 14 days from expiry.' },
  expiring: { label: 'Expiring', icon: HourglassIcon, color: 'var(--status-expiring)', hint: '14 days or less until it lapses unless its owner justifies it.' },
  overdue: { label: 'Overdue', icon: AlarmClockIcon, color: 'var(--status-overdue)', hint: 'Past expiry; the next sweep will lapse or escalate it.' },
  lapsed: { label: 'Lapsed', icon: CircleSlashIcon, color: 'var(--status-lapsed)', hint: 'Nobody stood behind it. No longer applied, kept on record, can be restored.' },
  renewed: { label: 'Renewed', icon: RefreshCwIcon, color: 'var(--status-active)', hint: 'Its owner justified it and renewed it.' },
  escalated: { label: 'Escalated', icon: ShieldAlertIcon, color: 'var(--status-escalated)', hint: 'Critical rule past expiry: the Chief Actuary must decide. Still enforced.' },
  orphaned: { label: 'Orphaned', icon: UserXIcon, color: 'var(--status-orphan)', hint: 'Its owner left the company. The Chief Actuary is accountable until she reassigns it.' },
  restored: { label: 'Restored', icon: RotateCcwIcon, color: 'var(--brand)', hint: 'Lapsed, then brought back with a reason.' },
  retired: { label: 'Retired', icon: ArchiveIcon, color: 'var(--status-lapsed)', hint: 'Retired on purpose.' },
}

export function tone(color: string): React.CSSProperties {
  return {
    color: `color-mix(in oklab, ${color} 72%, var(--ink))`,
    background: `color-mix(in oklab, ${color} 13%, transparent)`,
    borderColor: `color-mix(in oklab, ${color} 30%, transparent)`,
  }
}


export const EVENT_COPY: Record<string, string> = {
  created: 'created',
  imported: 'registered',
  reassigned: 'reassigned',
  flagged_orphan: 'flagged as orphan',
  justification_submitted: 'justification submitted',
  renewed: 'renewed',
  lightened: 'lightened',
  lapsed: 'lapsed',
  escalated: 'escalated',
  revived: 'restored',
  revival_requested: 'revival requested',
  date_advanced: 'Time Machine',
}
