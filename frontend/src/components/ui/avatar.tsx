import type * as React from 'react'
import { initials } from '@/lib/format'
import { cn } from '@/lib/utils'

const HUES = [250, 200, 160, 30, 330, 280, 15, 185]

/** Initials avatar with a stable hue per person. Greyed + dashed ring when the person has left. */
export function Avatar({
  name,
  left = false,
  className,
  ...props
}: React.ComponentProps<'span'> & { name: string; left?: boolean }) {
  let sum = 0
  for (let i = 0; i < name.length; i++) sum += name.charCodeAt(i)
  const hue = HUES[sum % HUES.length] ?? 250
  return (
    <span
      role="img"
      aria-label={left ? `${name} (left the company)` : name}
      className={cn(
        'inline-flex size-8 shrink-0 select-none items-center justify-center rounded-full text-xs font-semibold',
        left && 'opacity-60 grayscale ring-2 ring-status-escalated/60 ring-offset-1 ring-offset-surface',
        className,
      )}
      style={{ background: `oklch(0.9 0.05 ${hue})`, color: `oklch(0.35 0.12 ${hue})` }}
      {...props}
    >
      {initials(name)}
    </span>
  )
}
