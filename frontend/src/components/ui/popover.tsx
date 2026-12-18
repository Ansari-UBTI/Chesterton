import { Popover as P } from 'radix-ui'
import type * as React from 'react'
import { cn } from '@/lib/utils'

export const Popover = P.Root
export const PopoverTrigger = P.Trigger
export const PopoverClose = P.Close

export function PopoverContent({ className, align = 'end', sideOffset = 8, ...props }: React.ComponentProps<typeof P.Content>) {
  return (
    <P.Portal>
      <P.Content
        align={align}
        sideOffset={sideOffset}
        className={cn(
          'z-50 w-80 rounded-xl border border-border bg-surface p-4 text-ink shadow-soft outline-none animate-in fade-in-0 zoom-in-95',
          className,
        )}
        {...props}
      />
    </P.Portal>
  )
}
