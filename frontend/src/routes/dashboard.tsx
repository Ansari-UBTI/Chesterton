import {
  ActivityIcon,
  ArrowRightIcon,
  BellRingIcon,
  CircleSlashIcon,
  ClockIcon,
  HandCoinsIcon,
  HourglassIcon,
  ListChecksIcon,
  ShieldAlertIcon,
  SparklesIcon,
  TrendingDownIcon,
  UserXIcon,
} from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { Link } from 'react-router'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { axisProps, chartTooltip, gridProps } from '@/components/charts/chart'
import { Gauge, KpiCard, KpiSkeleton } from '@/components/dashboard/kpi-card'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { CountdownChip, RuleId, StatusPill } from '@/components/rules/badges'
import { EVENT_COPY, STATUS_META } from '@/components/rules/status-meta'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import type { Dashboard, DisplayStatus } from '@/lib/api'
import { formatDate, formatINR } from '@/lib/format'
import { useDashboard } from '@/lib/hooks'
import { changedRuleIds, useLapseMoment } from '@/lib/lapse-moment'
import { useMe } from '@/lib/me'
import { cn } from '@/lib/utils'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const monthLabel = (ym: string) => {
  const [y, m] = ym.split('-')
  return `${MONTHS[Number(m) - 1] ?? ''} ${y?.slice(2) ?? ''}`
}
const asStatus = (s: string) => s as DisplayStatus

function greeting(): string {
  const h = new Date().getHours() // wall clock is fine for a greeting; business dates use simulated_today
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

function Kpis({ d }: { d: Dashboard }) {
  const k = d.kpis
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" data-testid="kpis">
      <KpiCard
        hero
        label="Hours saved"
        value={k.hours_saved.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
        icon={ClockIcon}
        accent="var(--sunset-2)"
        hint="Staff time no longer spent on lapsed rules: hours reported in the 90 days before each lapse, per month, × months since."
        sub="Staff time freed by lapsed rules"
      />
      <KpiCard
        label="Overcharge removed"
        value={`${formatINR(k.overcharge_removed)}/yr`}
        icon={TrendingDownIcon}
        accent="var(--status-active)"
        hint="Premium that lapsed pricing rules added in the 12 months before they lapsed."
        sub="From lapsed pricing rules"
      />
      <KpiCard
        label="Deals lost to active rules"
        value={k.deals_lost}
        icon={HandCoinsIcon}
        accent="var(--status-overdue)"
        hint="Lost quotes in the last 12 months where a rule still in force added premium."
        sub={`${formatINR(k.deals_lost_premium)} of premium quoted`}
      />
      <KpiCard
        label="Active rules"
        value={k.active}
        icon={ListChecksIcon}
        hint="Rules currently in force with an active status."
        sub={
          k.renewed_with_weak_reason > 0
            ? `${k.renewed_with_weak_reason} renewed with a weak reason`
            : 'Each has an owner, reason and expiry'
        }
      />
      <KpiCard
        label="Expiring ≤ 14 days"
        value={k.expiring}
        icon={HourglassIcon}
        accent="var(--status-expiring)"
        hint="Active rules 14 days or less from expiry. Owners get reminders at 14, 7 and 1 day(s)."
        sub="Lapse unless the owner justifies them"
      />
      <KpiCard
        label="Orphaned"
        value={k.orphaned}
        icon={UserXIcon}
        accent="var(--status-orphan)"
        hint="Rules in force whose owner has left the company. The Chief Actuary is accountable."
        sub="Owner has left the company"
      />
      <KpiCard
        label="Lapsed"
        value={k.lapsed}
        icon={CircleSlashIcon}
        accent="var(--status-lapsed)"
        hint="Rules that stopped applying because nobody justified them. Kept on record; can be restored."
        sub="Nobody stood behind them"
      />
      <KpiCard
        label="Escalated"
        value={k.escalated}
        icon={ShieldAlertIcon}
        accent="var(--status-escalated)"
        hint="Critical rules past expiry: they stay enforced until the Chief Actuary decides."
        sub="Critical: still enforced"
      />
    </div>
  )
}

function ExpiryTimeline({ d }: { d: Dashboard }) {
  const changed = changedRuleIds(useLapseMoment())
  const items = d.expiry_timeline
  return (
    <Card>
      <CardHeader>
        <CardTitle>Expiry timeline</CardTitle>
        <CardDescription>Rules in force that expire in the next 90 days, from {formatDate(d.today)}.</CardDescription>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted">Nothing expires in the next 90 days.</p>
        ) : (
          <>
            <div className="relative mb-7 mt-2 h-8" aria-hidden>
              <div className="absolute inset-x-0 top-1/2 h-px bg-border" />
              <div
                className="absolute left-0 top-1/2 h-1.5 -translate-y-1/2 rounded-full bg-status-expiring/25"
                style={{ width: `${(14 / 90) * 100}%` }}
              />
              {[0, 14, 30, 60, 90].map((t) => (
                <span
                  key={t}
                  className="absolute top-full mt-0.5 -translate-x-1/2 text-[11px] text-muted"
                  style={{ left: `${(t / 90) * 100}%` }}
                >
                  {t === 0 ? 'Today' : `${t}d`}
                </span>
              ))}
              {items.map((i) => (
                <span
                  key={i.rule_id}
                  className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface"
                  style={{
                    left: `${(Math.max(0, Math.min(90, i.days_left)) / 90) * 100}%`,
                    background: STATUS_META[asStatus(i.display_status)].color,
                  }}
                />
              ))}
            </div>
            <ul className="divide-y divide-border">
              {items.map((i) => (
                <li
                  key={i.rule_id}
                  className={cn('flex items-center gap-3 py-2.5', changed.has(i.rule_id) && 'animate-lapse')}
                >
                  <RuleId id={i.rule_id} className="w-9 shrink-0" />
                  <Link to={`/rules/${i.rule_id}`} className="min-w-0 flex-1 truncate text-sm hover:text-brand">
                    {i.title}
                  </Link>
                  <StatusPill status={asStatus(i.display_status)} />
                  <CountdownChip
                    today={d.today}
                    expiry={i.expiry_date}
                    status={asStatus(i.display_status)}
                    className="hidden sm:inline-flex"
                  />
                </li>
              ))}
            </ul>
          </>
        )}
      </CardContent>
    </Card>
  )
}

function HoursByRule({ d }: { d: Dashboard }) {
  const data = d.hours_by_rule
    .filter((h) => h.hours_lost > 0)
    .slice(0, 10)
    .map((h) => ({
      ...h,
      in_force: h.status === 'lapsed' ? 0 : h.hours_lost,
      lapsed: h.status === 'lapsed' ? h.hours_lost : 0,
    }))
  return (
    <Card>
      <CardHeader>
        <CardTitle>Hours lost by rule</CardTitle>
        <CardDescription>Staff-reported time, last 12 months. Grey = lapsed.</CardDescription>
      </CardHeader>
      <CardContent className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ left: 0, right: 16 }}>
            <CartesianGrid {...gridProps} horizontal={false} vertical />
            <XAxis type="number" {...axisProps} />
            <YAxis type="category" dataKey="rule_id" width={40} {...axisProps} />
            <Tooltip
              cursor={{ fill: 'var(--surface-2)' }}
              content={chartTooltip(
                (v) => `${v.toLocaleString('en-IN')} h`,
                (id) => data.find((x) => x.rule_id === id)?.title ?? id,
              )}
            />
            <Bar dataKey="in_force" stackId="h" name="Rule in force" fill="var(--brand)" radius={[0, 6, 6, 0]} barSize={16} />
            <Bar dataKey="lapsed" stackId="h" name="Lapsed rule" fill="var(--status-lapsed)" radius={[0, 6, 6, 0]} barSize={16} />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  )
}

function SavingsOverTime({ d }: { d: Dashboard }) {
  const data = d.lapsed_over_time.map((p) => ({ ...p, label: monthLabel(p.month) }))
  return (
    <Card>
      <CardHeader>
        <CardTitle>Lapsed rules and hours saved</CardTitle>
        <CardDescription>Since rules were registered in Chesterton (Jul 2026).</CardDescription>
      </CardHeader>
      <CardContent className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ left: -12, right: 8 }}>
            <defs>
              <linearGradient id="hoursFill" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0%" stopColor="var(--sunset-2)" stopOpacity={0.35} />
                <stop offset="100%" stopColor="var(--sunset-2)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid {...gridProps} />
            <XAxis dataKey="label" {...axisProps} />
            <YAxis yAxisId="h" {...axisProps} />
            <YAxis yAxisId="n" orientation="right" allowDecimals={false} {...axisProps} />
            <Tooltip
              content={chartTooltip((v, name) => (name === 'Hours saved' ? `${v.toFixed(1)} h` : String(v)))}
            />
            <Area
              yAxisId="h"
              type="monotone"
              dataKey="hours_saved"
              name="Hours saved"
              stroke="var(--sunset-2)"
              strokeWidth={2}
              fill="url(#hoursFill)"
            />
            <Area
              yAxisId="n"
              type="stepAfter"
              dataKey="lapsed"
              name="Lapsed rules"
              stroke="var(--status-lapsed)"
              strokeWidth={2}
              fill="transparent"
            />
          </AreaChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  )
}

function Accumulation({ d }: { d: Dashboard }) {
  const a = d.accumulation
  return (
    <Card>
      <CardHeader>
        <CardTitle>Campus accumulation</CardTitle>
        <CardDescription>Sum insured on active DLF Porur policies vs the R10 limit.</CardDescription>
      </CardHeader>
      <CardContent>
        {a ? (
          <>
            <Gauge percent={a.percent} label={`of ${formatINR(a.limit)} limit`} />
            <p className="num mt-2 text-center text-sm text-muted">
              {formatINR(a.used)} used · {formatINR(Math.max(0, a.limit - a.used))} headroom
            </p>
            <div className="mt-3 flex justify-center">
              <Link to="/rules/R10" className="text-xs text-brand hover:underline">
                R10 Campus accumulation limit
              </Link>
            </div>
          </>
        ) : (
          <p className="py-8 text-center text-sm text-muted">No accumulation rule in force.</p>
        )}
      </CardContent>
    </Card>
  )
}

const SEVERITY = {
  high: 'var(--status-escalated)',
  medium: 'var(--status-expiring)',
  low: 'var(--muted)',
} as const

function NeedsAttention({ d }: { d: Dashboard }) {
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between">
        <div>
          <CardTitle>Needs attention</CardTitle>
          <CardDescription>Fences nobody is standing behind yet.</CardDescription>
        </div>
        <Button asChild variant="ghost" size="sm">
          <Link to="/inbox">
            Inbox <ArrowRightIcon />
          </Link>
        </Button>
      </CardHeader>
      <CardContent>
        {d.needs_attention.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">All clear. Every rule in force has someone behind it.</p>
        ) : (
          <ul className="grid gap-2">
            {d.needs_attention.slice(0, 7).map((a) => (
              <li key={a.rule_id}>
                <Link
                  to={`/rules/${a.rule_id}`}
                  className="flex items-start gap-3 rounded-lg border border-border p-3 transition-colors hover:bg-surface-2"
                >
                  <span
                    aria-hidden
                    className="mt-1.5 size-2 shrink-0 rounded-full"
                    style={{ background: SEVERITY[a.severity] }}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2">
                      <RuleId id={a.rule_id} />
                      <span className="truncate text-sm font-medium">{a.title}</span>
                    </span>
                    <span className="mt-0.5 block text-xs text-muted">
                      {a.reason} · {a.accountable_name}
                    </span>
                  </span>
                  <span className="sr-only">Severity {a.severity}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

function RecentChanges({ d }: { d: Dashboard }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Recent changes</CardTitle>
        <CardDescription>Latest decisions and sweeps.</CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="relative grid gap-3 border-l border-border pl-4">
          {d.recent_changes.map((c) => (
            <li key={c.id} className="relative">
              <span
                aria-hidden
                className="absolute -left-[21px] top-1.5 size-2.5 rounded-full border-2 border-surface bg-brand"
              />
              <p className="text-sm">
                <Link to={`/rules/${c.rule_id}`} className="font-mono text-xs font-medium text-brand hover:underline">
                  {c.rule_id}
                </Link>{' '}
                {EVENT_COPY[c.event] ?? c.event.replace(/_/g, ' ')} <span className="text-muted">by {c.actor_name}</span>
              </p>
              <p className="num text-xs text-muted">{formatDate(c.event_date)}</p>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}

function LapseBanner() {
  const moment = useLapseMoment()
  const reduce = useReducedMotion()
  if (!moment || moment.changes.length === 0) return null
  return (
    <motion.div
      initial={reduce ? false : { opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      className="relative mb-6 overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-soft"
      role="status"
      data-testid="lapse-banner"
    >
      <div aria-hidden className="lapse-sweep absolute inset-0 opacity-20" />
      <div className="relative flex flex-wrap items-center gap-3">
        <span className="flex size-9 items-center justify-center rounded-full bg-sunset text-white">
          <BellRingIcon className="size-4" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold">
            Time Machine: {formatDate(moment.from_date)} → {formatDate(moment.to_date)}
          </p>
          <p className="text-sm text-muted">
            {moment.changes.map((c) => `${c.rule_id} ${c.after}`).join(' · ')} · hours saved{' '}
            {moment.hours_saved_before.toFixed(1)} → {moment.hours_saved_after.toFixed(1)} · overcharge removed{' '}
            {formatINR(moment.overcharge_removed_after)}/yr
          </p>
        </div>
        <Badge variant="sunset">{moment.notifications_sent} notifications sent</Badge>
      </div>
    </motion.div>
  )
}

export function Component() {
  const { data: me } = useMe()
  const { data: d, isPending, isError, refetch } = useDashboard()
  if (!me) return null

  return (
    <>
      <PageHeader
        eyebrow={d ? `Today in Chesterton · ${formatDate(d.today)}` : <Skeleton className="h-3 w-48" />}
        title={
          <>
            {greeting()}, <span className="text-sunset">{me.user.name.split(' ')[0]}</span>
          </>
        }
        description="Every rule must prove it is still needed. Rules lapse unless their owner stands behind them."
        actions={
          <Button asChild variant="secondary">
            <Link to="/rules">
              <ListChecksIcon /> Rules register
            </Link>
          </Button>
        }
      />
      <LapseBanner />

      {isError ? (
        <EmptyState
          icon={ActivityIcon}
          title="The dashboard didn't load"
          action={<Button onClick={() => void refetch()}>Try again</Button>}
        />
      ) : isPending ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 8 }, (_, i) => (
              <KpiSkeleton key={i} />
            ))}
          </div>
          <div className="mt-6 grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-80 rounded-xl" />
            <Skeleton className="h-80 rounded-xl" />
          </div>
        </>
      ) : (
        <>
          <Kpis d={d} />
          <div className="mt-6 grid gap-4 xl:grid-cols-[3fr_2fr]">
            <ExpiryTimeline d={d} />
            <NeedsAttention d={d} />
          </div>
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <HoursByRule d={d} />
            <SavingsOverTime d={d} />
          </div>
          <div className="mt-4 grid gap-4 lg:grid-cols-[1fr_2fr]">
            <Accumulation d={d} />
            <RecentChanges d={d} />
          </div>
          <p className="mt-6 flex items-center gap-1.5 text-xs text-muted">
            <SparklesIcon className="size-3.5" aria-hidden /> AI advises, humans decide. All data is fictional demo
            data.
          </p>
        </>
      )}
    </>
  )
}
