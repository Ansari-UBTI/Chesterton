import { PanelLeftCloseIcon, PanelLeftOpenIcon } from 'lucide-react'
import { NavLink } from 'react-router'
import { Logo } from '@/components/brand/logo'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useMe } from '@/lib/me'
import { cn } from '@/lib/utils'
import { adminNav, mainNav, type NavItem, visible } from './nav'

function Item({ item, collapsed, onNavigate }: { item: NavItem; collapsed: boolean; onNavigate?: () => void }) {
  const link = (
    <NavLink
      to={item.to}
      end={item.to === '/rules'}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          'group relative flex h-9 items-center gap-3 rounded-lg px-2.5 text-sm font-medium text-muted transition-colors hover:bg-surface-2 hover:text-ink',
          isActive && 'bg-brand-soft text-brand hover:bg-brand-soft hover:text-brand',
          collapsed && 'justify-center px-0',
        )
      }
    >
      <item.icon className="size-[18px] shrink-0" aria-hidden />
      {collapsed ? <span className="sr-only">{item.label}</span> : <span className="truncate">{item.label}</span>}
    </NavLink>
  )
  if (!collapsed) return link
  return (
    <Tooltip>
      <TooltipTrigger asChild>{link}</TooltipTrigger>
      <TooltipContent side="right">{item.label}</TooltipContent>
    </Tooltip>
  )
}

export function SidebarNav({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const { data: me } = useMe()
  const role = me?.user.role
  const admin = visible(adminNav, role)
  return (
    <nav aria-label="Main" className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 py-2">
      <ul className="flex flex-col gap-0.5">
        {visible(mainNav, role).map((item) => (
          <li key={item.to}>
            <Item item={item} collapsed={collapsed} {...(onNavigate ? { onNavigate } : {})} />
          </li>
        ))}
      </ul>
      {admin.length > 0 && (
        <div>
          {!collapsed && <p className="px-2.5 pb-1.5 text-xs font-medium uppercase tracking-wider text-muted/80">Admin</p>}
          <ul className="flex flex-col gap-0.5">
            {admin.map((item) => (
              <li key={item.to}>
                <Item item={item} collapsed={collapsed} {...(onNavigate ? { onNavigate } : {})} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </nav>
  )
}

export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  return (
    <aside
      className={cn(
        'sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-200 lg:flex',
        collapsed ? 'w-[68px]' : 'w-60',
      )}
    >
      <div className={cn('flex h-16 items-center px-4', collapsed && 'justify-center px-0')}>
        <NavLink to="/dashboard" aria-label="Chesterton home" className="rounded-lg">
          <Logo collapsed={collapsed} />
        </NavLink>
      </div>
      <SidebarNav collapsed={collapsed} />
      <div className={cn('border-t border-border p-3', collapsed && 'flex justify-center')}>
        <button
          type="button"
          onClick={onToggle}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="flex h-9 w-full items-center gap-3 rounded-lg px-2.5 text-sm text-muted hover:bg-surface-2 hover:text-ink"
        >
          {collapsed ? <PanelLeftOpenIcon className="mx-auto size-[18px]" /> : <PanelLeftCloseIcon className="size-[18px]" />}
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </aside>
  )
}
