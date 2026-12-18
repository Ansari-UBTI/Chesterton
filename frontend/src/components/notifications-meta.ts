import {
  AlarmClockIcon,
  BellIcon,
  CircleSlashIcon,
  type LucideIcon,
  PartyPopperIcon,
  RotateCcwIcon,
  ShieldAlertIcon,
  UserPlusIcon,
  UserXIcon,
} from 'lucide-react'

export const KIND_META: Record<string, { label: string; icon: LucideIcon; color: string }> = {
  reminder_14: { label: '14-day reminder', icon: AlarmClockIcon, color: 'var(--status-expiring)' },
  reminder_7: { label: '7-day reminder', icon: AlarmClockIcon, color: 'var(--status-expiring)' },
  reminder_1: { label: 'Final reminder', icon: AlarmClockIcon, color: 'var(--status-overdue)' },
  expiring: { label: 'Expiring', icon: AlarmClockIcon, color: 'var(--status-expiring)' },
  expiring_critical: { label: 'Critical expiring', icon: ShieldAlertIcon, color: 'var(--status-escalated)' },
  lapsed: { label: 'Lapsed', icon: CircleSlashIcon, color: 'var(--status-lapsed)' },
  escalated: { label: 'Escalated', icon: ShieldAlertIcon, color: 'var(--status-escalated)' },
  orphaned: { label: 'Orphaned', icon: UserXIcon, color: 'var(--status-orphan)' },
  orphan: { label: 'Orphaned', icon: UserXIcon, color: 'var(--status-orphan)' },
  reassigned: { label: 'Assigned to you', icon: UserPlusIcon, color: 'var(--brand)' },
  revival_requested: { label: 'Revival requested', icon: RotateCcwIcon, color: 'var(--brand)' },
  good_news: { label: 'Good news', icon: PartyPopperIcon, color: 'var(--status-active)' },
}

export function kindMeta(kind: string) {
  return KIND_META[kind] ?? { label: kind.replace(/_/g, ' '), icon: BellIcon, color: 'var(--muted)' }
}

