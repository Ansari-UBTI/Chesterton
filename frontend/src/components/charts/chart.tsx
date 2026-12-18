import type { TooltipContentProps } from 'recharts'

export const axisProps = {
  stroke: 'var(--muted)',
  fontSize: 12,
  tickLine: false,
  axisLine: false,
} as const

export const gridProps = { stroke: 'var(--border)', strokeDasharray: '3 3', vertical: false } as const

/** Recharts tooltip in the Dusk style. `format` turns a raw value into display text (₹, hours, …). */
export function chartTooltip(format: (value: number, name: string) => string, title?: (label: string) => string) {
  return function ChartTooltip({ active, payload, label }: TooltipContentProps) {
    if (!active || payload.length === 0) return null
    const heading = title ? title(String(label)) : String(label)
    return (
      <div className="rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-soft">
        <p className="mb-1 font-medium text-ink">{heading}</p>
        {payload.map((p) => (
          <p key={String(p.dataKey)} className="num flex items-center gap-2 text-muted">
            <span aria-hidden className="size-2 rounded-full" style={{ background: p.color ?? 'var(--brand)' }} />
            {String(p.name)}: <span className="font-medium text-ink">{format(Number(p.value), String(p.name))}</span>
          </p>
        ))}
      </div>
    )
  }
}
