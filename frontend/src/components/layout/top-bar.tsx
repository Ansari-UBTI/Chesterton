import {
  BellIcon,
  CalendarDaysIcon,
  ChevronRightIcon,
  LogOutIcon,
  MenuIcon,
  MonitorIcon,
  MoonIcon,
  SearchIcon,
  SunIcon,
  UserRoundCogIcon,
} from 'lucide-react'
import { Fragment, useState } from 'react'
import { Link, useMatches } from 'react-router'
import { Logo } from '@/components/brand/logo'
import { type Theme, useTheme } from '@/components/theme-provider'
import { Avatar } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { signOut } from '@/lib/auth/session'
import { formatDate } from '@/lib/format'
import { useMe, useToday, useViewAs } from '@/lib/me'
import { SidebarNav } from './sidebar'

export interface RouteHandle {
  crumb?: string
}

function Breadcrumbs() {
  const crumbs = useMatches()
    .map((m) => ({ id: m.id, path: m.pathname, crumb: (m.handle as RouteHandle | undefined)?.crumb }))
    .filter((m): m is { id: string; path: string; crumb: string } => Boolean(m.crumb))
  if (crumbs.length === 0) return null
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 md:block">
      <ol className="flex items-center gap-1.5 text-sm">
        {crumbs.map((c, i) => (
          <Fragment key={c.id}>
            {i > 0 && <ChevronRightIcon aria-hidden className="size-3.5 text-muted" />}
            <li className="truncate">
              {i === crumbs.length - 1 ? (
                <span aria-current="page" className="font-medium text-ink">
                  {c.crumb}
                </span>
              ) : (
                <Link to={c.path} className="text-muted hover:text-ink">
                  {c.crumb}
                </Link>
              )}
            </li>
          </Fragment>
        ))}
      </ol>
    </nav>
  )
}

/** "Today in Chesterton" pill. Admins get the Time Machine popover in Phase 3. */
function SimulatedDatePill() {
  const { data, isLoading } = useToday()
  if (isLoading || !data) return <Skeleton className="h-8 w-44 rounded-full" />
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          tabIndex={0}
          className="inline-flex h-8 items-center gap-2 rounded-full border border-border bg-surface px-3 text-[13px] shadow-sm"
        >
          <CalendarDaysIcon aria-hidden className="size-4 text-sunset-2" />
          <span className="hidden text-muted sm:inline">Today in Chesterton:</span>
          <span className="num font-medium">{formatDate(data.today)}</span>
        </span>
      </TooltipTrigger>
      <TooltipContent>All expiries and KPIs are relative to this simulated date.</TooltipContent>
    </Tooltip>
  )
}

const THEME_ICON: Record<Theme, typeof SunIcon> = { light: SunIcon, dark: MoonIcon, system: MonitorIcon }

function UserMenu() {
  const { data: me } = useMe()
  const { theme, setTheme } = useTheme()
  const viewAs = useViewAs()
  if (!me) return <Skeleton className="size-8 rounded-full" />
  const canSwitch = me.demo_mode && me.view_as_options.length > 0
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label={`Account menu for ${me.user.name}`}
          className="flex items-center gap-2 rounded-full p-0.5 pr-0.5 hover:bg-surface-2 md:pr-3"
        >
          <Avatar name={me.user.name} />
          <span className="hidden text-left leading-tight md:block">
            <span className="block text-[13px] font-medium">{me.user.name}</span>
            <span className="block text-xs capitalize text-muted">{me.user.role}</span>
          </span>
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="text-ink">
          <span className="block text-sm font-medium">{me.real_user.name}</span>
          <span className="block truncate text-xs font-normal text-muted">{me.real_user.email}</span>
        </DropdownMenuLabel>
        {canSwitch && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuLabel className="flex items-center gap-1.5">
              <UserRoundCogIcon className="size-3.5" /> View as (demo)
            </DropdownMenuLabel>
            <DropdownMenuRadioGroup
              value={me.viewing_as ? me.user.id : me.real_user.id}
              onValueChange={(id) => viewAs.mutate(id === me.real_user.id ? null : id)}
            >
              <DropdownMenuRadioItem value={me.real_user.id}>Myself ({me.real_user.title})</DropdownMenuRadioItem>
              {me.view_as_options.map((p) => (
                <DropdownMenuRadioItem key={p.id} value={p.id}>
                  <span className="truncate">
                    {p.name.split(' ')[0]} <span className="text-muted">· {p.title}</span>
                  </span>
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </>
        )}
        <DropdownMenuSeparator />
        <DropdownMenuLabel>Theme</DropdownMenuLabel>
        <DropdownMenuRadioGroup value={theme} onValueChange={(v) => setTheme(v as Theme)}>
          {(['light', 'dark', 'system'] as const).map((t) => {
            const Icon = THEME_ICON[t]
            return (
              <DropdownMenuRadioItem key={t} value={t} className="capitalize">
                <Icon /> {t}
              </DropdownMenuRadioItem>
            )
          })}
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => void signOut()}>
          <LogOutIcon /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function ThemeToggle() {
  const { resolved, setTheme } = useTheme()
  const next = resolved === 'dark' ? 'light' : 'dark'
  return (
    <Button variant="ghost" size="icon-sm" aria-label={`Switch to ${next} theme`} onClick={() => setTheme(next)}>
      {resolved === 'dark' ? <SunIcon /> : <MoonIcon />}
    </Button>
  )
}

export function TopBar({ onOpenSearch }: { onOpenSearch: () => void }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  return (
    <header className="glass sticky top-0 z-40 flex h-16 items-center gap-3 border-b border-border px-4 md:px-6 lg:px-8">
      <Button
        variant="ghost"
        size="icon-sm"
        className="lg:hidden"
        aria-label="Open navigation"
        onClick={() => setMobileOpen(true)}
      >
        <MenuIcon />
      </Button>
      <Dialog open={mobileOpen} onOpenChange={setMobileOpen}>
        <DialogContent className="left-0 top-0 h-dvh max-w-72 translate-x-0 translate-y-0 content-start rounded-none rounded-r-xl p-0">
          <DialogTitle className="sr-only">Navigation</DialogTitle>
          <div className="flex h-16 items-center px-4">
            <Logo />
          </div>
          <SidebarNav collapsed={false} onNavigate={() => setMobileOpen(false)} />
        </DialogContent>
      </Dialog>

      <Breadcrumbs />
      <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
        <SimulatedDatePill />
        <Button
          variant="secondary"
          size="sm"
          onClick={onOpenSearch}
          aria-label="Search (Ctrl+K)"
          className="hidden gap-2 text-muted sm:inline-flex"
        >
          <SearchIcon />
          <span className="hidden xl:inline">Search</span>
          <kbd className="rounded border border-border bg-surface-2 px-1.5 font-mono text-[11px]">⌘K</kbd>
        </Button>
        <Button variant="ghost" size="icon-sm" aria-label="Notifications" asChild>
          <Link to="/inbox">
            <BellIcon />
          </Link>
        </Button>
        <span className="hidden sm:inline-flex">
          <ThemeToggle />
        </span>
        <UserMenu />
      </div>
    </header>
  )
}
