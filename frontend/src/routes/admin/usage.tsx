import { useQuery } from '@tanstack/react-query'
import { ActivityIcon, CoinsIcon, GaugeIcon, HashIcon, TriangleAlertIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axisProps, chartTooltip, gridProps } from '@/components/charts/chart'
import { KpiCard, KpiSkeleton } from '@/components/dashboard/kpi-card'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { NativeSelect } from '@/components/ui/input'
import { api, type Schemas } from '@/lib/api'
import { formatDate, formatINR } from '@/lib/format'

const int = new Intl.NumberFormat('en-IN')
const ms = (v: number | null | undefined) => (v == null ? '–' : v >= 1000 ? `${(v / 1000).toFixed(1)} s` : `${Math.round(v)} ms`)
const usd = (v: number | null) => (v === null ? 'pricing not set' : `$${v.toFixed(v < 1 ? 4 : 2)}`)
const words = (s: string) => s.replace(/_/g, ' ')

const TokensTooltip = chartTooltip((v) => int.format(v), formatDate)

function UsageTable({ title, rows }: { title: string; rows: Schemas['UsageRow'][] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="num w-full min-w-[520px] text-sm [&_td]:py-2 [&_td:not(:first-child)]:text-right [&_th]:pb-2 [&_th:not(:first-child)]:text-right">
          <thead className="text-left text-xs text-muted">
            <tr>
              {['', 'Calls', 'Errors', 'Tokens in', 'Tokens out', 'Cost', 'p95'].map((h) => (
                <th key={h} className="font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-t border-border">
                <td>{words(r.key)}</td>
                <td>{r.calls}</td>
                <td>{r.errors}</td>
                <td>{int.format(r.input_tokens)}</td>
                <td>{int.format(r.output_tokens)}</td>
                <td>{usd(r.cost_usd)}</td>
                <td>{ms(r.p95_ms)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  )
}

export function Component() {
  const [days, setDays] = useState(30)
  const { data, isError, error } = useQuery({
    queryKey: ['admin', 'usage', days],
    queryFn: ({ signal }) => api.get('/api/admin/usage', { query: { days }, signal }),
  })
  const t = data?.totals
  const inr = t?.cost_usd != null && data?.usd_inr_rate ? formatINR(t.cost_usd * data.usd_inr_rate, { style: 'full' }) : null
  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="Usage & Metrics"
        description="What the AI costs, how fast it answers, and where time goes."
        actions={
          <NativeSelect aria-label="Period" className="w-36" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={1}>Last 24 hours</option>
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
          </NativeSelect>
        }
      />
      {data?.pricing_missing && (
        <p className="mb-5 flex items-center gap-2 rounded-lg border border-status-expiring/40 bg-status-expiring/10 p-3 text-sm">
          <TriangleAlertIcon aria-hidden className="size-4 shrink-0 text-status-expiring" />
          <span>
            Enter current Azure pricing in{' '}
            <Link to="/admin/settings" className="font-medium text-brand hover:underline">
              Settings
            </Link>{' '}
            to see costs. It applies to calls made after you save.
          </span>
        </p>
      )}
      {isError && <EmptyState icon={ActivityIcon} title="Usage could not be loaded" description={error.message} />}
      {!data && !isError && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <KpiSkeleton key={i} />
          ))}
        </div>
      )}
      {data && t && (
        <div className="grid gap-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard label="AI calls" icon={ActivityIcon} value={int.format(t.calls)} hint="Every chat, embedding and extraction call." sub={`${t.calls ? ((t.errors / t.calls) * 100).toFixed(1) : '0.0'}% failed`} />
            <KpiCard
              label="Tokens"
              icon={HashIcon}
              value={int.format(t.input_tokens + t.output_tokens)}
              hint="Input plus output. Reasoning tokens are part of output."
              sub={`${int.format(t.input_tokens)} in (${int.format(t.cached_tokens)} cached) · ${int.format(t.output_tokens)} out (${int.format(t.reasoning_tokens)} reasoning)`}
            />
            <KpiCard
              label="Cost"
              icon={CoinsIcon}
              value={t.cost_usd === null ? '–' : usd(t.cost_usd)}
              hint="From the prices in Settings at the time of each call."
              sub={[inr, t.unpriced_calls ? `${t.unpriced_calls} calls had no price set` : null].filter(Boolean).join(' · ') || 'All calls priced'}
            />
            <KpiCard label="Latency p95" icon={GaugeIcon} value={ms(t.p95_ms)} hint="95% of AI calls finish faster than this." sub={`p50 ${ms(t.p50_ms)} · first token ${ms(t.ttft_ms)}`} />
          </div>
          <Card>
            <CardHeader>
              <CardTitle>Tokens by day</CardTitle>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.by_day}>
                  <CartesianGrid {...gridProps} />
                  <XAxis dataKey="key" {...axisProps} tickFormatter={formatDate} />
                  <YAxis {...axisProps} width={64} tickFormatter={(v: number) => int.format(v)} />
                  <Tooltip content={TokensTooltip} cursor={{ fill: 'var(--surface-2)' }} />
                  <Bar dataKey="input_tokens" name="Input" stackId="t" fill="var(--brand)" maxBarSize={48} />
                  <Bar dataKey="output_tokens" name="Output" stackId="t" fill="var(--sunset-2)" radius={[4, 4, 0, 0]} maxBarSize={48} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
          <UsageTable title="By feature" rows={data.by_feature} />
          <UsageTable title="By model" rows={data.by_model} />
          <div className="grid gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Slowest traces</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="num divide-y divide-border text-sm">
                  {data.slowest.map((s) => (
                    <li key={s.id}>
                      <Link to={`/admin/traces/${s.id}`} className="flex justify-between gap-3 py-2 hover:text-brand">
                        <span className="truncate">{s.name}</span>
                        <span>{ms(s.duration_ms)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Slowest API routes (p95)</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="num divide-y divide-border text-sm">
                  {data.routes.slice(0, 10).map((r) => (
                    <li key={r.method + r.route} className="flex justify-between gap-3 py-2">
                      <span className="truncate font-mono text-xs leading-5">
                        {r.method} {r.route}
                      </span>
                      <span className="shrink-0">
                        {ms(r.p95_ms)} <span className="text-muted">· {r.calls}×</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </>
  )
}
