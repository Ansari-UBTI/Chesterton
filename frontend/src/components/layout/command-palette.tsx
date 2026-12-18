import { MoonIcon, ShieldIcon, SunIcon } from 'lucide-react'
import { useEffect } from 'react'
import { useNavigate } from 'react-router'
import { useTheme } from '@/components/theme-provider'
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command'
import { useRules } from '@/lib/hooks'
import { useMe } from '@/lib/me'
import { adminNav, mainNav, visible } from './nav'

/** ⌘K / Ctrl+K: pages, rules and tenants. */
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const navigate = useNavigate()
  const { data: me } = useMe()
  const { resolved, setTheme } = useTheme()
  const { data: rules } = useRules()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        onOpenChange(!open)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onOpenChange])

  const go = (to: string) => {
    onOpenChange(false)
    void navigate(to)
  }
  const pages = [...visible(mainNav, me?.user.role), ...visible(adminNav, me?.user.role)]

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} label="Search Chesterton">
      <CommandInput placeholder="Search pages, rules, tenants…" />
      <CommandList>
        <CommandEmpty>No results.</CommandEmpty>
        <CommandGroup heading="Pages">
          {pages.map((p) => (
            <CommandItem key={p.to} value={`${p.label} ${p.keywords ?? ''}`} onSelect={() => go(p.to)}>
              <p.icon />
              {p.label}
            </CommandItem>
          ))}
        </CommandGroup>
        {rules && rules.length > 0 && (
          <CommandGroup heading="Rules">
            {rules.map((r) => (
              <CommandItem key={r.id} value={`${r.id} ${r.title} ${r.owner.name}`} onSelect={() => go(`/rules/${r.id}`)}>
                <ShieldIcon />
                <span className="font-mono text-xs text-muted">{r.id}</span>
                <span className="truncate">{r.title}</span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
        <CommandGroup heading="Preferences">
          <CommandItem
            value="toggle theme dark light"
            onSelect={() => {
              setTheme(resolved === 'dark' ? 'light' : 'dark')
              onOpenChange(false)
            }}
          >
            {resolved === 'dark' ? <SunIcon /> : <MoonIcon />}
            Switch to {resolved === 'dark' ? 'light' : 'dark'} theme
          </CommandItem>
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  )
}
