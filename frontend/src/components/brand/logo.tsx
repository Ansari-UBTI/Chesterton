import { useId } from 'react'
import { cn } from '@/lib/utils'

/** Sunset semicircle over three fence posts. */
export function LogoMark({ className, postsClassName = 'fill-ink' }: { className?: string; postsClassName?: string }) {
  const id = useId()
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn('size-8', className)}>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#FDB45C" />
          <stop offset=".45" stopColor="#F2704E" />
          <stop offset="1" stopColor="#C2417A" />
        </linearGradient>
      </defs>
      <path d="M5 19a11 11 0 0 1 22 0z" fill={`url(#${id})`} />
      <g className={postsClassName}>
        <rect x="8" y="14.5" width="2.6" height="12" rx=".7" />
        <rect x="14.7" y="12.5" width="2.6" height="14" rx=".7" />
        <rect x="21.4" y="14.5" width="2.6" height="12" rx=".7" />
        <rect x="5" y="20" width="22" height="1.8" rx=".6" />
      </g>
    </svg>
  )
}

export function Logo({ collapsed = false, className }: { collapsed?: boolean; className?: string }) {
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)}>
      <LogoMark />
      {!collapsed && <span className="text-[17px] font-semibold tracking-tight">Chesterton</span>}
    </span>
  )
}

/** Official Microsoft four-square logo. */
export function MicrosoftLogo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 21 21" aria-hidden className={cn('size-5', className)}>
      <rect x="1" y="1" width="9" height="9" fill="#F25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
      <rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
      <rect x="11" y="11" width="9" height="9" fill="#FFB900" />
    </svg>
  )
}
