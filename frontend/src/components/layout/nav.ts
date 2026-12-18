import {
  ActivityIcon,
  Building2Icon,
  CalculatorIcon,
  FileSearchIcon,
  InboxIcon,
  LayoutDashboardIcon,
  ListChecksIcon,
  type LucideIcon,
  MessageSquareWarningIcon,
  NetworkIcon,
  SettingsIcon,
  UsersIcon,
} from 'lucide-react'
import type { Role } from '@/lib/me'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  /** Roles that see this item (admin always does). Empty = everyone. */
  roles?: Role[]
  keywords?: string
}

export const mainNav: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboardIcon, keywords: 'kpi home overview' },
  { to: '/rules', label: 'Rules', icon: ListChecksIcon, keywords: 'register fences loadings' },
  { to: '/rules/import', label: 'Rule Finder', icon: FileSearchIcon, roles: ['owner'], keywords: 'import memo upload' },
  { to: '/report', label: 'Report cost', icon: MessageSquareWarningIcon, keywords: 'hours lost deal' },
  { to: '/quotes', label: 'Quote Workbench', icon: CalculatorIcon, keywords: 'price premium waterfall' },
  { to: '/campus', label: 'Campus', icon: Building2Icon, keywords: 'dlf porur blocks hub map' },
  { to: '/graph', label: 'Knowledge Graph', icon: NetworkIcon, keywords: 'fence map relations' },
  { to: '/inbox', label: 'Inbox', icon: InboxIcon, keywords: 'notifications actions escalations' },
]

export const adminNav: NavItem[] = [
  { to: '/admin/usage', label: 'Usage & Metrics', icon: ActivityIcon, roles: ['admin'], keywords: 'tokens cost latency traces' },
  { to: '/admin/users', label: 'Users & roles', icon: UsersIcon, roles: ['admin'], keywords: 'identities personas' },
  { to: '/admin/settings', label: 'Settings', icon: SettingsIcon, roles: ['admin'], keywords: 'pricing inr window' },
]

export function visible(items: NavItem[], role: Role | undefined): NavItem[] {
  return items.filter((i) => !i.roles || role === 'admin' || (role !== undefined && i.roles.includes(role)))
}
