import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { CalculatorIcon, FlagIcon, RotateCcwIcon } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axisProps, gridProps } from '@/components/charts/chart'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { NativeSelect } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { api, type Schemas } from '@/lib/api'
import { formatDate, formatINR } from '@/lib/format'
import { cn } from '@/lib/utils'

type Price = Schemas['PriceOut']

interface WaterfallBar {
  name: string
  title: string
  base: number
  amount: number
  model?: number
  up?: number
  down?: number
  final?: number
}

function bars(p: Price): WaterfallBar[] {
  const steps = p.steps
    .filter((s) => Math.abs(s.impact) >= 0.5)
    .map((s) => ({
      name: s.rule_id,
      title: s.label,
      base: Math.min(s.before, s.after),
      amount: s.impact,
      ...(s.impact > 0 ? { up: s.impact } : { down: -s.impact }),
    }))
  return [
    { name: 'Model', title: 'GLM model premium', base: 0, model: p.model_premium, amount: p.model_premium },
    ...steps,
    { name: 'Final', title: 'Final premium', base: 0, final: p.final_premium, amount: p.final_premium },
  ]
}

const words = (s: string) => s.replace(/_/g, ' ')

export function Component() {
  const [params, setParams] = useSearchParams()
  const tenantId = params.get('tenant') ?? 'T032'
  const [without, setWithout] = useState<string[]>([])
  const tenants = useQuery({
    queryKey: ['quotes', 'tenants'],
    queryFn: ({ signal }) => api.get('/api/quotes/tenants', { signal }),
    staleTime: 5 * 60_000,
  })
  const price = useQuery({
    queryKey: ['quotes', 'price', tenantId, without],
    queryFn: ({ signal }) => api.get('/api/quotes/price', { query: { tenant_id: tenantId, without }, signal }),
    placeholderData: keepPreviousData,
  })
  const p = price.data
  const competitor = p?.last_quote?.competitor_premium ?? null
  const toggle = (id: string) => setWithout((w) => (w.includes(id) ? w.filter((x) => x !== id) : [...w, id]))

  return (
    <>
      <PageHeader
        eyebrow="Quote Workbench"
        title="See what each rule adds to a price"
        description="Pick a tenant. Switch a rule off to preview the price without it. Nothing is changed."
      />
      <Field label="Tenant" htmlFor="tenant" className="mb-6 max-w-md">
        <NativeSelect
          id="tenant"
          value={tenantId}
          onChange={(e) => {
            setWithout([])
            setParams({ tenant: e.target.value }, { replace: true })
          }}
        >
          {tenants.data?.map((t) => (
            <option key={t.id} value={t.id}>
              {t.company_name} · {t.building_name}
            </option>
          ))}
        </NativeSelect>
      </Field>

      {price.isError && <EmptyState icon={CalculatorIcon} title="This tenant could not be priced" description={price.error.message} />}
      {!p && !price.isError && <Skeleton className="h-96 rounded-xl" />}
      {p && (
        <div className={cn('grid items-start gap-6 transition-opacity xl:grid-cols-[minmax(0,1fr)_360px]', price.isPlaceholderData && 'opacity-60')}>
          <div className="grid gap-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex flex-wrap items-baseline justify-between gap-2">
                  <span>
                    Final premium{' '}
                    <span data-testid="final-premium" className="num text-[28px] font-semibold">
                      {formatINR(p.final_premium, { style: 'full' })}
                    </span>
                  </span>
                  {without.length > 0 && (
                    <span className="num text-sm font-medium text-status-active">
                      {formatINR(p.final_premium - p.price_with_all_rules, { style: 'full', signed: true })} without {without.join(', ')}
                    </span>
                  )}
                </CardTitle>
                <CardDescription>
                  {competitor !== null && p.last_quote
                    ? `A competitor quoted ${formatINR(competitor, { style: 'full' })} on ${formatDate(p.last_quote.quote_date)} (our quote: ${p.last_quote.outcome}).`
                    : 'No competitor price on record.'}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="h-80">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={bars(p)} margin={{ top: 8, right: 8, left: 8 }}>
                      <CartesianGrid {...gridProps} />
                      <XAxis dataKey="name" {...axisProps} />
                      <YAxis {...axisProps} width={72} tickFormatter={(v: number) => formatINR(v)} />
                      <Tooltip
                        cursor={{ fill: 'var(--surface-2)' }}
                        content={({ active, payload }) => {
                          const b = payload[0]?.payload as WaterfallBar | undefined
                          if (!active || !b) return null
                          const step = b.name !== 'Model' && b.name !== 'Final'
                          return (
                            <div className="max-w-64 rounded-lg border border-border bg-surface px-3 py-2 text-xs shadow-soft">
                              <p className="font-medium">{b.title}</p>
                              <p className="num mt-1 text-sm font-semibold">{formatINR(b.amount, { style: 'full', signed: step })}</p>
                            </div>
                          )
                        }}
                      />
                      {competitor !== null && (
                        <ReferenceLine
                          y={competitor}
                          stroke="var(--muted)"
                          strokeDasharray="5 4"
                          ifOverflow="extendDomain"
                          label={{ value: 'Competitor', position: 'insideTopLeft', fill: 'var(--muted)', fontSize: 11 }}
                        />
                      )}
                      <Bar dataKey="base" stackId="w" fill="transparent" isAnimationActive={false} />
                      <Bar dataKey="model" stackId="w" fill="var(--brand)" radius={4} maxBarSize={64} isAnimationActive={false} />
                      <Bar dataKey="up" stackId="w" fill="var(--status-overdue)" radius={4} maxBarSize={64} isAnimationActive={false} />
                      <Bar dataKey="down" stackId="w" fill="var(--status-active)" radius={4} maxBarSize={64} isAnimationActive={false} />
                      <Bar dataKey="final" stackId="w" fill="var(--ink)" radius={4} maxBarSize={64} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>How the model gets to {formatINR(p.model_premium, { style: 'full' })}</CardTitle>
                <CardDescription>
                  Starts at {formatINR(p.base_premium, { style: 'full' })}: the base rate on {formatINR(p.tenant.sum_insured)} sum insured.
                </CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="num w-full text-sm">
                  <thead className="text-left text-xs text-muted">
                    <tr>
                      <th className="py-2 font-medium">Factor</th>
                      <th className="font-medium">Level</th>
                      <th className="text-right font-medium">Multiplier</th>
                      <th className="text-right font-medium">Premium so far</th>
                    </tr>
                  </thead>
                  <tbody>
                    {p.factors.map((f) => (
                      <tr key={f.factor} className="border-t border-border">
                        <td className="py-2 capitalize">{words(f.factor)}</td>
                        <td>{words(f.level)}</td>
                        <td className="text-right">×{f.relativity.toFixed(2)}</td>
                        <td className="text-right">{formatINR(f.running_premium, { style: 'full' })}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4">
            <Card>
              <CardHeader>
                <CardTitle>Rules on this price</CardTitle>
                <CardDescription>Untick a rule to preview the price without it.</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-2">
                {p.all_steps.length === 0 && <p className="text-sm text-muted">No rule changes this price.</p>}
                {p.all_steps.map((s) => (
                  <label key={s.rule_id} className="flex cursor-pointer items-start gap-3 rounded-lg border border-border p-3 text-sm hover:bg-surface-2">
                    <input
                      type="checkbox"
                      className="mt-0.5 size-4 accent-brand"
                      checked={!without.includes(s.rule_id)}
                      onChange={() => toggle(s.rule_id)}
                      aria-label={`Apply ${s.rule_id}`}
                    />
                    <span className="min-w-0 flex-1">
                      <Link to={`/rules/${s.rule_id}`} className="font-medium hover:text-brand">
                        {s.label}
                      </Link>
                      <span className="num block text-xs text-muted">{formatINR(s.impact, { style: 'full', signed: true })}</span>
                    </span>
                  </label>
                ))}
                {without.length > 0 && (
                  <Button variant="ghost" size="sm" onClick={() => setWithout([])}>
                    <RotateCcwIcon /> Put all rules back
                  </Button>
                )}
              </CardContent>
            </Card>
            {p.flags.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle>Before you can issue</CardTitle>
                </CardHeader>
                <CardContent className="grid gap-2 text-sm">
                  {p.flags.map((f) => (
                    <p key={f.rule_id} className="flex gap-2">
                      <FlagIcon aria-hidden className={cn('mt-0.5 size-4 shrink-0', f.blocking ? 'text-status-escalated' : 'text-status-expiring')} />
                      <span>
                        {f.message} <span className="font-mono text-xs text-muted">{f.rule_id}</span>
                      </span>
                    </p>
                  ))}
                </CardContent>
              </Card>
            )}
            <Card>
              <CardHeader>
                <CardTitle>{p.building.name}</CardTitle>
              </CardHeader>
              <CardContent>
                <dl className="num grid grid-cols-2 gap-y-2 text-sm [&_dd]:text-right [&_dt]:text-muted">
                  <dt>Floor</dt>
                  <dd>{p.floors}</dd>
                  <dt>Occupancy</dt>
                  <dd className="capitalize">{words(p.tenant.occupancy_type)}</dd>
                  <dt>Flood zone</dt>
                  <dd className="capitalize">{p.building.flood_zone}</dd>
                  <dt>Built</dt>
                  <dd>{p.building.year_built}</dd>
                  <dt>EV chargers</dt>
                  <dd>{p.building.ev_chargers}</dd>
                  <dt>Sprinkler test</dt>
                  <dd>{formatDate(p.building.sprinkler_last_tested)}</dd>
                  <dt>Claims, 3 years</dt>
                  <dd>{p.claims_last_3y}</dd>
                </dl>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </>
  )
}
