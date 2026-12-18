import { Command as Cmdk } from 'cmdk'
import { SearchIcon } from 'lucide-react'
import { Dialog as D } from 'radix-ui'
import type * as React from 'react'
import { cn } from '@/lib/utils'

export function CommandDialog({
  open,
  onOpenChange,
  children,
  label = 'Search',
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  children: React.ReactNode
  label?: string
}) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-black/40 backdrop-blur-[2px] animate-in fade-in-0" />
        <D.Content
          aria-describedby={undefined}
          className="fixed left-1/2 top-[18%] z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-xl border border-border bg-surface shadow-soft animate-in fade-in-0 zoom-in-95"
        >
          <D.Title className="sr-only">{label}</D.Title>
          <Cmdk label={label} className="flex flex-col" loop>
            {children}
          </Cmdk>
        </D.Content>
      </D.Portal>
    </D.Root>
  )
}

export function CommandInput(props: React.ComponentProps<typeof Cmdk.Input>) {
  return (
    <div className="flex items-center gap-2 border-b border-border px-4">
      <SearchIcon className="size-4 text-muted" />
      <Cmdk.Input className="h-12 w-full bg-transparent text-sm outline-none placeholder:text-muted" {...props} />
    </div>
  )
}

export function CommandList({ className, ...props }: React.ComponentProps<typeof Cmdk.List>) {
  return <Cmdk.List className={cn('max-h-80 overflow-y-auto p-2', className)} {...props} />
}

export function CommandEmpty(props: React.ComponentProps<typeof Cmdk.Empty>) {
  return <Cmdk.Empty className="py-8 text-center text-sm text-muted" {...props} />
}

export function CommandGroup({ className, ...props }: React.ComponentProps<typeof Cmdk.Group>) {
  return (
    <Cmdk.Group
      className={cn(
        '[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-muted',
        className,
      )}
      {...props}
    />
  )
}

export function CommandItem({ className, ...props }: React.ComponentProps<typeof Cmdk.Item>) {
  return (
    <Cmdk.Item
      className={cn(
        "flex cursor-default items-center gap-2 rounded-md px-2 py-2 text-sm outline-none data-[selected=true]:bg-surface-2 [&_svg:not([class*='size-'])]:size-4 [&_svg]:text-muted",
        className,
      )}
      {...props}
    />
  )
}
