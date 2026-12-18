/** Formatting helpers. Money is INR with Indian digit grouping (CLAUDE.md rule 9). */

const LAKH = 1_00_000
const CRORE = 1_00_00_000

const groupedINR = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })

function trimDecimal(n: number, digits = 1): string {
  return n.toFixed(digits).replace(/\.0+$/, '').replace(/(\.\d*?)0+$/, '$1')
}

export interface FormatINROptions {
  /** 'compact' (default): ₹12.5 Cr / ₹4.2 L / ₹25,000. 'full': ₹1,25,00,000. */
  style?: 'compact' | 'full'
  /** Prefix positive numbers with '+' (for deltas). */
  signed?: boolean
}

export function formatINR(value: number | string | null | undefined, opts: FormatINROptions = {}): string {
  if (value === null || value === undefined || value === '') return '–'
  const n = typeof value === 'string' ? Number(value) : value
  if (!Number.isFinite(n)) return '–'
  const sign = n < 0 ? '−' : opts.signed && n > 0 ? '+' : ''
  const abs = Math.abs(n)
  let body: string
  if (opts.style !== 'full' && abs >= CRORE) body = `${trimDecimal(abs / CRORE)} Cr`
  else if (opts.style !== 'full' && abs >= LAKH) body = `${trimDecimal(abs / LAKH)} L`
  else body = groupedINR.format(Math.round(abs))
  return `${sign}₹${body}`
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '–'
  return `${value.toFixed(digits)}%`
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] as const

/** Parse 'YYYY-MM-DD' as a calendar date (no timezone shifts). */
export function parseISODate(iso: string): { y: number; m: number; d: number } {
  const [y = 'NaN', m = 'NaN', d = 'NaN'] = iso.slice(0, 10).split('-')
  return { y: Number(y), m: Number(m), d: Number(d) }
}

/** '2026-12-18' → '18 Dec 2026' */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '–'
  const { y, m, d } = parseISODate(iso)
  const mon = MONTHS[m - 1]
  return mon ? `${d} ${mon} ${y}` : '–'
}

function toUTCDays(iso: string): number {
  const { y, m, d } = parseISODate(iso)
  return Date.UTC(y, m - 1, d) / 86_400_000
}

/** Whole days from `today` to `target` (negative when target is in the past). */
export function daysBetween(today: string, target: string): number {
  return Math.round(toUTCDays(target) - toUTCDays(today))
}

/** Countdown chip copy: '13 days left', 'Expires today', 'Overdue by 2 days'. */
export function countdownLabel(today: string, expiry: string): string {
  const days = daysBetween(today, expiry)
  if (days === 0) return 'Expires today'
  if (days > 0) return `${days} day${days === 1 ? '' : 's'} left`
  const over = -days
  return `Overdue by ${over} day${over === 1 ? '' : 's'}`
}

/** Add calendar months to an ISO date, clamping to month end (same as the backend's add_months). */
export function addMonthsISO(iso: string, months: number): string {
  const { y, m, d } = parseISODate(iso)
  const index = m - 1 + months
  const year = y + Math.floor(index / 12)
  const month = (((index % 12) + 12) % 12) + 1
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate()
  return `${year}-${String(month).padStart(2, '0')}-${String(Math.min(d, last)).padStart(2, '0')}`
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? '')
    .join('')
}
