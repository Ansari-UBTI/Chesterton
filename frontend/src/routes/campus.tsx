import { useQuery } from '@tanstack/react-query'
import { Building2Icon, type LucideIcon, PlugZapIcon, ScaleIcon, ShowerHeadIcon, WavesIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { api, type Schemas } from '@/lib/api'
import { formatDate, formatINR } from '@/lib/format'
import { cn } from '@/lib/utils'

type Building = Schemas['CampusBuilding']
type Overlay = 'flood' | 'ev' | 'sprinkler' | 'rules'

const OCCUPANCY: Record<string, { label: string; color: string }> = {
  it_office: { label: 'IT office', color: '#6e72d8' },
  server_room: { label: 'Server room', color: '#c2417a' },
  food_court: { label: 'Food court', color: '#f2704e' },
  retail: { label: 'Retail', color: '#fdb45c' },
  cinema: { label: 'Cinema', color: '#8b5cf6' },
  gym: { label: 'Gym', color: '#10b981' },
  bank_branch: { label: 'Bank branch', color: '#0e7490' },
  entertainment: { label: 'Entertainment', color: '#a3883b' },
}
const OVERLAYS: { key: Overlay; label: string; icon: LucideIcon }[] = [
  { key: 'flood', label: 'Flood zone', icon: WavesIcon },
  { key: 'ev', label: 'EV chargers', icon: PlugZapIcon },
  { key: 'sprinkler', label: 'Sprinkler test overdue', icon: ShowerHeadIcon },
  { key: 'rules', label: 'Rules applying', icon: ScaleIcon },
]

function overlayText(b: Building, o: Overlay): { text: string; alert: boolean } | null {
  if (o === 'flood') return { text: `${b.facts.flood_zone} flood`, alert: b.facts.flood_zone === 'high' }
  if (o === 'ev') return b.facts.ev_chargers > 0 ? { text: `${b.facts.ev_chargers} chargers`, alert: false } : null
  if (o === 'sprinkler') return b.sprinkler_test_overdue ? { text: 'Test overdue', alert: true } : null
  return { text: `${b.rules.length} rules`, alert: false }
}

function Tile({ b, overlays, onOpen }: { b: Building; overlays: Overlay[]; onOpen: () => void }) {
  const floors = Array.from({ length: b.floors }, (_, i) => b.floors - i)
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex flex-col gap-3 rounded-xl border border-border bg-surface p-4 text-left shadow-soft transition-transform hover:-translate-y-0.5 hover:border-brand/40"
    >
      <span className="flex items-baseline justify-between gap-2">
        <span className="font-semibold">{b.facts.name}</span>
        <span className="num text-xs text-muted">{b.tenants.length} tenants</span>
      </span>
      <span aria-hidden className="grid gap-[3px]">
        {floors.map((f) => {
          const on = b.tenants.filter((t) => t.floor_from <= f && t.floor_to >= f)
          return (
            <span key={f} className={cn('flex gap-[3px]', b.floors > 4 ? 'h-2' : 'h-6')}>
              {on.length === 0 ? (
                <span className="flex-1 rounded-[2px] bg-surface-2" />
              ) : (
                on.map((t) => (
                  <span key={t.id} className="flex-1 rounded-[2px]" style={{ background: OCCUPANCY[t.occupancy_type]?.color ?? 'var(--muted)' }} />
                ))
              )}
            </span>
          )
        })}
      </span>
      <span className="mt-auto flex min-h-6 flex-wrap gap-1.5">
        {OVERLAYS.filter((o) => overlays.includes(o.key)).map(({ key, icon: Icon }) => {
          const chip = overlayText(b, key)
          return (
            chip && (
              <span
                key={key}
                className={cn(
                  'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs capitalize',
                  chip.alert ? 'border-status-overdue/50 bg-status-overdue/10' : 'border-border text-muted',
                )}
              >
                <Icon aria-hidden className="size-3" /> {chip.text}
              </span>
            )
          )
        })}
      </span>
    </button>
  )
}

export function Component() {
  const { data, isPending, isError, error } = useQuery({
    queryKey: ['campus'],
    queryFn: ({ signal }) => api.get('/api/campus', { signal }),
  })
  const [overlays, setOverlays] = useState<Overlay[]>(['flood', 'sprinkler'])
  const [openId, setOpenId] = useState<string | null>(null)
  const open = data?.find((b) => b.facts.id === openId)
  const used = new Set(data?.flatMap((b) => b.tenants.map((t) => t.occupancy_type)))

  return (
    <>
      <PageHeader
        eyebrow="Campus"
        title="DLF Porur, floor by floor"
        description="Ten blocks and The Hub. Open a building to see its tenants, cover, claims and the rules that apply there."
      />
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Overlays">
        {OVERLAYS.map(({ key, label, icon: Icon }) => (
          <Button
            key={key}
            size="sm"
            variant={overlays.includes(key) ? 'default' : 'secondary'}
            aria-pressed={overlays.includes(key)}
            onClick={() => setOverlays((o) => (o.includes(key) ? o.filter((x) => x !== key) : [...o, key]))}
          >
            <Icon /> {label}
          </Button>
        ))}
      </div>
      <ul className="mb-5 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted" aria-label="Floor colours">
        {Object.entries(OCCUPANCY)
          .filter(([k]) => used.has(k))
          .map(([k, o]) => (
            <li key={k} className="flex items-center gap-1.5">
              <span aria-hidden className="size-2.5 rounded-[2px]" style={{ background: o.color }} /> {o.label}
            </li>
          ))}
      </ul>
      {isError && <EmptyState icon={Building2Icon} title="The campus could not be loaded" description={error.message} />}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {isPending && Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-52 rounded-xl" />)}
        {data?.map((b) => <Tile key={b.facts.id} b={b} overlays={overlays} onOpen={() => setOpenId(b.facts.id)} />)}
      </div>

      <Sheet open={openId !== null} onOpenChange={(o) => !o && setOpenId(null)}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>{open?.facts.name ?? 'Building'}</SheetTitle>
            <SheetDescription className="capitalize">
              {open && `${open.facts.flood_zone} flood zone · built ${open.facts.year_built}`}
            </SheetDescription>
          </SheetHeader>
          {open && (
            <div className="grid gap-6 overflow-y-auto p-5">
              {open.noc_expiring && (
                <p className="rounded-lg border border-status-escalated/40 bg-status-escalated/10 p-3 text-sm">
                  The Fire NOC runs out on {formatDate(open.facts.fire_noc_valid_till)}. Policies can't start after that until it is renewed.
                </p>
              )}
              <dl className="num grid grid-cols-2 gap-3 text-sm">
                {(
                  [
                    ['Active policies', String(open.active_policies)],
                    ['Insured now', formatINR(open.insured_total)],
                    ['Claims since 2019', String(open.claims)],
                    ['Paid or reserved', formatINR(open.claims_amount)],
                    ['Sprinkler test', formatDate(open.facts.sprinkler_last_tested)],
                    ['EV chargers', String(open.facts.ev_chargers)],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k} className="rounded-lg bg-surface-2 p-3">
                    <dt className="text-xs text-muted">{k}</dt>
                    <dd className="mt-0.5 font-semibold">{v}</dd>
                  </div>
                ))}
              </dl>
              <section>
                <h3 className="mb-2 text-sm font-semibold">Rules applying here</h3>
                <ul className="grid gap-1.5 text-sm">
                  {open.rules.map((r) => (
                    <li key={r.id}>
                      <Link to={`/rules/${r.id}`} className="flex gap-2 hover:text-brand">
                        <span className="font-mono text-xs leading-5 text-muted">{r.id}</span> {r.title}
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
              <section>
                <h3 className="mb-2 text-sm font-semibold">Tenants</h3>
                <ul className="grid gap-2 text-sm">
                  {open.tenants.map((t) => (
                    <li key={t.id}>
                      <Link to={`/quotes?tenant=${t.id}`} className="flex justify-between gap-3 rounded-lg border border-border p-3 hover:border-brand/40">
                        <span>
                          <span className="block font-medium">{t.company_name}</span>
                          <span className="text-xs text-muted">
                            Floor {t.floor_from === t.floor_to ? t.floor_from : `${t.floor_from}–${t.floor_to}`} ·{' '}
                            {OCCUPANCY[t.occupancy_type]?.label ?? t.occupancy_type}
                          </span>
                        </span>
                        <span className="num shrink-0">{formatINR(t.sum_insured)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </>
  )
}
