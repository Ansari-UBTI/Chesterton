import { FilterXIcon, ListChecksIcon, Rows3Icon, Rows4Icon, SearchIcon } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { EmptyState, PageHeader } from '@/components/layout/page'
import {
  CountdownChip,
  DoubleChargeBadge,
  OrphanBadge,
  OwnerChip,
  RuleId,
  StatusPill,
  TierBadge,
} from '@/components/rules/badges'
import { STATUS_META } from '@/components/rules/status-meta'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input, NativeSelect } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import type { DisplayStatus, RuleSummary } from '@/lib/api'
import { formatDate } from '@/lib/format'
import { useRules } from '@/lib/hooks'
import { useToday } from '@/lib/me'
import { cn } from '@/lib/utils'

const TYPES: Record<string, string> = {
  loading: 'Loading',
  discount_cap: 'Discount cap',
  process: 'Process',
  data: 'Model data',
  capping: 'Capping',
  minimum_premium: 'Minimum premium',
  referral: 'Referral',
  accumulation: 'Accumulation',
  regulatory: 'Regulatory',
}

function matches(r: RuleSummary, q: string): boolean {
  if (!q) return true
  const hay = `${r.id} ${r.title} ${r.description} ${r.owner.name} ${r.accountable.name}`.toLowerCase()
  return q
    .toLowerCase()
    .split(/\s+/)
    .every((w) => hay.includes(w))
}

export function Component() {
  const { data: rules, isPending, isError, refetch } = useRules()
  const { data: today } = useToday()
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const q = params.get('q') ?? ''
  const status = params.get('status') ?? ''
  const tier = params.get('tier') ?? ''
  const owner = params.get('owner') ?? ''
  const type = params.get('type') ?? ''
  const dense = params.get('density') === 'compact'

  const set = (key: string, value: string) =>
    setParams(
      (p) => {
        if (value) p.set(key, value)
        else p.delete(key)
        return p
      },
      { replace: true },
    )

  const owners = useMemo(() => {
    const m = new Map<string, string>()
    for (const r of rules ?? []) m.set(r.owner.id, r.owner.name + (r.owner.status === 'left' ? ' (left)' : ''))
    return [...m.entries()].sort((a, b) => a[1].localeCompare(b[1]))
  }, [rules])

  const filtered = useMemo(
    () =>
      (rules ?? []).filter(
        (r) =>
          matches(r, q) &&
          (!status ||
            r.display_status === status ||
            (status === 'orphaned' && r.is_orphan) ||
            (status === 'expiring' && r.is_expiring)) &&
          (!tier || r.tier === tier) &&
          (!owner || r.owner.id === owner) &&
          (!type || r.rule_type === type),
      ),
    [rules, q, status, tier, owner, type],
  )
  const filtering = Boolean(q || status || tier || owner || type)

  return (
    <>
      <PageHeader
        eyebrow="Register"
        title="Rules"
        description="Every manual rule on top of the GLM: who owns it, why it exists and when it lapses unless someone stands behind it."
      />

      <Card className="mb-4 flex flex-wrap items-center gap-2 p-3">
        <div className="relative min-w-56 flex-1">
          <SearchIcon aria-hidden className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input
            aria-label="Search rules"
            placeholder="Search by id, title or owner"
            className="pl-9"
            value={q}
            onChange={(e) => set('q', e.target.value)}
          />
        </div>
        <NativeSelect aria-label="Filter by status" className="w-36" value={status} onChange={(e) => set('status', e.target.value)}>
          <option value="">All statuses</option>
          {(Object.keys(STATUS_META) as DisplayStatus[])
            .filter((s) => s !== 'retired')
            .map((s) => (
              <option key={s} value={s}>
                {STATUS_META[s].label}
              </option>
            ))}
        </NativeSelect>
        <NativeSelect aria-label="Filter by tier" className="w-32" value={tier} onChange={(e) => set('tier', e.target.value)}>
          <option value="">All tiers</option>
          <option value="critical">Critical</option>
          <option value="standard">Standard</option>
          <option value="light">Light</option>
        </NativeSelect>
        <NativeSelect aria-label="Filter by owner" className="w-44" value={owner} onChange={(e) => set('owner', e.target.value)}>
          <option value="">All owners</option>
          {owners.map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect aria-label="Filter by type" className="w-40" value={type} onChange={(e) => set('type', e.target.value)}>
          <option value="">All types</option>
          {Object.entries(TYPES).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </NativeSelect>
        {filtering && (
          <Button variant="ghost" size="sm" onClick={() => setParams(dense ? { density: 'compact' } : {}, { replace: true })}>
            <FilterXIcon /> Clear
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={dense ? 'Comfortable rows' : 'Compact rows'}
          onClick={() => set('density', dense ? '' : 'compact')}
        >
          {dense ? <Rows3Icon /> : <Rows4Icon />}
        </Button>
      </Card>

      {isError ? (
        <EmptyState icon={ListChecksIcon} title="Rules didn't load" action={<Button onClick={() => void refetch()}>Try again</Button>} />
      ) : isPending || !today ? (
        <Card className="p-4">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="mb-2 h-12" />
          ))}
        </Card>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={SearchIcon}
          title="No rules match"
          description="Try a different search or clear the filters."
          action={
            <Button variant="secondary" onClick={() => setParams({}, { replace: true })}>
              Clear filters
            </Button>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="max-h-[calc(100dvh-280px)] overflow-auto">
            <table className="w-full min-w-[960px] text-sm">
              <caption className="sr-only">Rules register, {filtered.length} rules</caption>
              <thead className="sticky top-0 z-10 bg-surface/95 text-left text-xs font-medium uppercase tracking-wider text-muted backdrop-blur">
                <tr className="border-b border-border">
                  <th scope="col" className="px-4 py-3">Rule</th>
                  <th scope="col" className="px-3 py-3">Status</th>
                  <th scope="col" className="px-3 py-3">Effect</th>
                  <th scope="col" className="px-3 py-3">Owner</th>
                  <th scope="col" className="px-3 py-3">Expiry</th>
                  <th scope="col" className="px-3 py-3 text-right">Hours lost (12m)</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => void navigate(`/rules/${r.id}`)}
                    className={cn(
                      'cursor-pointer border-b border-border last:border-0 transition-colors hover:bg-surface-2/70',
                      r.display_status === 'lapsed' && 'text-muted',
                    )}
                    data-testid={`rule-row-${r.id}`}
                  >
                    <td className={cn('px-4', dense ? 'py-2' : 'py-3.5')}>
                      <div className="flex items-start gap-3">
                        <RuleId id={r.id} className="mt-0.5 w-8 shrink-0" />
                        <div className="min-w-0">
                          <Link
                            to={`/rules/${r.id}`}
                            onClick={(e) => e.stopPropagation()}
                            className={cn('font-medium text-ink hover:text-brand', r.display_status === 'lapsed' && 'lapsed-title text-muted')}
                          >
                            {r.title}
                          </Link>
                          {!dense && (
                            <div className="mt-1.5 flex flex-wrap gap-1.5">
                              <TierBadge tier={r.tier} />
                              {r.is_orphan && r.is_enforced && r.display_status !== 'orphaned' && <OrphanBadge />}
                              {r.double_charge && r.is_enforced && <DoubleChargeBadge factor={r.overlaps_glm_factor} compact />}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-3">
                      <StatusPill status={r.display_status} />
                    </td>
                    <td className="px-3 text-muted">{r.effect_label}</td>
                    <td className="px-3">
                      <OwnerChip person={r.owner} />
                    </td>
                    <td className="px-3">
                      <div className="flex flex-col items-start gap-1">
                        <span className="num text-[13px]">{formatDate(r.lapsed_on ?? r.expiry_date)}</span>
                        {r.display_status === 'lapsed' ? (
                          <span className="text-xs text-muted">Lapsed</span>
                        ) : (
                          <CountdownChip today={today.today} expiry={r.expiry_date} status={r.display_status} />
                        )}
                      </div>
                    </td>
                    <td className="num px-3 text-right">{r.hours_lost_12m.toLocaleString('en-IN')} h</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-border px-4 py-2.5 text-xs text-muted">
            {filtered.length} of {rules.length} rules · Expiring = 14 days or less · Dates relative to {formatDate(today.today)}
          </div>
        </Card>
      )}
    </>
  )
}
