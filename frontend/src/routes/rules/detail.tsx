import {
  ArrowLeftIcon,
  IndianRupeeIcon,
  ClockIcon,
  FileTextIcon,
  HistoryIcon,
  MessageSquareWarningIcon,
  RotateCcwIcon,
  ScaleIcon,
  ShieldCheckIcon,
  TriangleAlertIcon,
  UserRoundCogIcon,
} from 'lucide-react'
import { lazy, type ReactNode, Suspense, useState } from 'react'
import { Link, useParams } from 'react-router'
import { toast } from 'sonner'
import { EmptyState } from '@/components/layout/page'
import {
  CountdownChip,
  DoubleChargeBadge,
  OrphanBadge,
  OwnerChip,
  RuleId,
  StatusPill,
  TierBadge,
} from '@/components/rules/badges'
import { DecideAi, type Lighter, ScorecardAi } from '@/components/ai/rule-ai'
import { type AiCheck, DecidePanel } from '@/components/rules/decide-panel'
import { EVENT_COPY, STATUS_META } from '@/components/rules/status-meta'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { NativeSelect, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { RuleDetail } from '@/lib/api'
import { formatDate, formatINR } from '@/lib/format'
import { useReassign, useRequestRevival, useRevive, useRule, useRuleCostReports, useRuleHistory } from '@/lib/hooks'
import { useToday } from '@/lib/me'
import { cn } from '@/lib/utils'

const VERDICT = {
  strong_case_to_keep: { label: 'Strong case to keep', color: 'var(--status-active)', icon: ShieldCheckIcon },
  review: { label: 'Needs a closer look', color: 'var(--status-expiring)', icon: ScaleIcon },
  weak_case_to_keep: { label: 'Weak case to keep', color: 'var(--status-escalated)', icon: TriangleAlertIcon },
} as const

function Bar({ value, max, color }: { value: number; max: number; color: string }) {
  return (
    <div className="mt-1.5 h-1.5 rounded-full bg-surface-2" aria-hidden>
      <div className="h-full rounded-full" style={{ width: `${max > 0 ? Math.min(100, (value / max) * 100) : 0}%`, background: color }} />
    </div>
  )
}

function Metric({ label, value, bar }: { label: string; value: ReactNode; bar?: ReactNode }) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm text-muted">{label}</span>
        <span className="num text-sm font-semibold">{value}</span>
      </div>
      {bar}
    </div>
  )
}

function Scorecard({ rule, aiSlot }: { rule: RuleDetail; aiSlot?: ReactNode }) {
  const s = rule.scorecard
  const v = VERDICT[s.verdict]
  const flood = rule.overlaps_glm_factor?.replace(/_/g, ' ')
  return (
    <div className="grid gap-4">
      <div
        className="flex items-start gap-3 rounded-xl border p-4"
        style={{ borderColor: `color-mix(in oklab, ${v.color} 35%, transparent)`, background: `color-mix(in oklab, ${v.color} 8%, transparent)` }}
        data-testid="verdict"
      >
        <v.icon aria-hidden className="mt-0.5 size-5 shrink-0" style={{ color: v.color }} />
        <div>
          <p className="font-semibold">{v.label}</p>
          <ul className="mt-1 list-disc pl-4 text-sm text-muted">
            {s.verdict_reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        </div>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Card className="shadow-none">
          <CardHeader>
            <CardTitle className="text-sm">Cost (last 12 months)</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3">
            <Metric label="Hours lost" value={`${s.hours_lost} h`} bar={<Bar value={s.hours_lost} max={150} color="var(--status-overdue)" />} />
            <Metric label="Deal value lost" value={formatINR(s.deal_value_lost)} />
            <Metric label="Premium added" value={formatINR(s.premium_added)} />
            <Metric
              label="Lost quotes where it added premium"
              value={`${s.lost_quotes_with_rule} of ${s.quotes_affected}`}
              bar={<Bar value={s.lost_quotes_with_rule} max={Math.max(1, s.quotes_affected)} color="var(--status-escalated)" />}
            />
          </CardContent>
        </Card>
        <Card className="shadow-none">
          <CardHeader>
            <CardTitle className="text-sm">Benefit</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3">
            <Metric
              label="Related claims since it was created"
              value={s.related_claims_since_created}
              bar={<Bar value={s.related_claims_since_created} max={10} color="var(--status-active)" />}
            />
            <Metric label="Their total amount" value={formatINR(s.related_claims_amount)} />
            <Metric
              label="Does the model already price it?"
              value={s.model_already_prices ? `Yes: ${flood}` : 'No'}
            />
            {rule.savings && (
              <>
                <Metric label="Hours saved since lapse" value={`${rule.savings.hours_saved} h`} />
                <Metric label="Overcharge removed" value={`${formatINR(rule.savings.overcharge_removed)}/yr`} />
              </>
            )}
          </CardContent>
        </Card>
      </div>
      {aiSlot}
      {rule.double_charge_detail && (
        <Card className="shadow-none">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <TriangleAlertIcon aria-hidden className="size-4 text-status-expiring" /> Double charge against the GLM
            </CardTitle>
            <CardDescription>{rule.double_charge_detail.worst_case}</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full min-w-[480px] text-sm">
              <thead className="text-left text-xs uppercase tracking-wider text-muted">
                <tr>
                  <th scope="col" className="py-2">Building</th>
                  <th scope="col" className="py-2">Level</th>
                  <th scope="col" className="py-2 text-right">Model</th>
                  <th scope="col" className="py-2 text-right">× Rule</th>
                  <th scope="col" className="py-2 text-right">Combined</th>
                </tr>
              </thead>
              <tbody>
                {rule.double_charge_detail.rows.map((r) => (
                  <tr key={r.building_id} className="border-t border-border">
                    <td className="py-2">{r.building_name}</td>
                    <td className="py-2 capitalize text-muted">{r.level.replace(/_/g, ' ')}</td>
                    <td className="num py-2 text-right">{r.model_relativity.toFixed(2)}</td>
                    <td className="num py-2 text-right">{r.rule_factor.toFixed(2)}</td>
                    <td className={cn('num py-2 text-right font-semibold', r.combined_load >= 1.4 && 'text-status-escalated')}>
                      {r.combined_load.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  )
}

function History({ id }: { id: string }) {
  const { data, isPending } = useRuleHistory(id)
  if (isPending) return <Skeleton className="h-64 rounded-xl" />
  if (!data?.length) return <EmptyState icon={HistoryIcon} title="No history yet" />
  return (
    <ol className="relative grid gap-4 border-l border-border pl-5" data-testid="history">
      {data.map((h) => (
        <li key={h.id} className="relative">
          <span
            aria-hidden
            className="absolute -left-[26px] top-1 size-3 rounded-full border-2 border-surface"
            style={{
              background:
                h.event === 'lapsed'
                  ? 'var(--status-lapsed)'
                  : h.event === 'escalated'
                    ? 'var(--status-escalated)'
                    : h.event === 'flagged_orphan'
                      ? 'var(--status-orphan)'
                      : 'var(--brand)',
            }}
          />
          <p className="text-sm font-medium capitalize">{EVENT_COPY[h.event] ?? h.event.replace(/_/g, ' ')}</p>
          <p className="num text-xs text-muted">
            {formatDate(h.event_date)} · {h.actor ? h.actor.name : 'Chesterton (automatic)'}
          </p>
          {h.details && <p className="mt-1 text-sm text-muted">{h.details}</p>}
        </li>
      ))}
    </ol>
  )
}

function CostReports({ id }: { id: string }) {
  const { data, isPending } = useRuleCostReports(id)
  if (isPending) return <Skeleton className="h-64 rounded-xl" />
  if (!data?.length)
    return (
      <EmptyState
        icon={MessageSquareWarningIcon}
        title="No cost reports yet"
        description="Has this rule cost you time or a deal? Tell us."
        action={
          <Button asChild>
            <Link to={`/report?rule=${id}`}>Report cost</Link>
          </Button>
        }
      />
    )
  return (
    <Card className="overflow-x-auto shadow-none">
      <table className="w-full min-w-[640px] text-sm">
        <thead className="text-left text-xs uppercase tracking-wider text-muted">
          <tr className="border-b border-border">
            <th scope="col" className="px-4 py-2.5">Date</th>
            <th scope="col" className="px-3 py-2.5">Reported by</th>
            <th scope="col" className="px-3 py-2.5 text-right">Hours</th>
            <th scope="col" className="px-3 py-2.5 text-right">Deal lost</th>
            <th scope="col" className="px-3 py-2.5">Note</th>
          </tr>
        </thead>
        <tbody>
          {data.map((c) => (
            <tr key={c.id} className="border-b border-border last:border-0">
              <td className="num whitespace-nowrap px-4 py-2.5">{formatDate(c.report_date)}</td>
              <td className="px-3 py-2.5">{c.reporter.name}</td>
              <td className="num px-3 py-2.5 text-right">{c.hours_lost}</td>
              <td className="num px-3 py-2.5 text-right">{c.deal_value_lost ? formatINR(c.deal_value_lost) : '–'}</td>
              <td className="px-3 py-2.5 text-muted">
                {c.note}
                {c.source === 'ai_parsed' && <span className="ml-1.5 text-[11px] text-brand">(AI-parsed)</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function Source({ rule }: { rule: RuleDetail }) {
  const doc = rule.source
  if (!doc) return <EmptyState icon={FileTextIcon} title="No source document" description="This rule was not traced to a memo." />
  const parts = doc.highlight ? doc.body.split(doc.highlight) : [doc.body]
  return (
    <Card className="shadow-none">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <span className="font-mono text-xs text-muted">{doc.id}</span> {doc.title}
        </CardTitle>
        <CardDescription>
          {doc.doc_type.replace(/_/g, ' ')} · {formatDate(doc.doc_date)}
          {doc.author_name ? ` · ${doc.author_name}` : ''}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="rounded-lg bg-surface-2/60 p-4 text-sm leading-relaxed whitespace-pre-wrap">
          {parts.map((p, i) => (
            <span key={i}>
              {p}
              {i < parts.length - 1 && (
                <mark className="rounded bg-sunset-1/35 px-0.5 text-ink" title="The recorded reason for this rule">
                  {doc.highlight}
                </mark>
              )}
            </span>
          ))}
        </div>
        <p className="mt-3 text-sm">
          <span className="text-muted">Recorded reason: </span>
          {rule.original_reason}
        </p>
      </CardContent>
    </Card>
  )
}

function OwnerCard({ rule }: { rule: RuleDetail }) {
  const orphan = rule.is_orphan
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Owner</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3">
        <OwnerChip person={rule.owner} size="md" />
        {orphan ? (
          <p className="rounded-lg bg-status-orphan/10 p-3 text-sm">
            <strong>{rule.owner.name}</strong> left the company. <strong>{rule.accountable.name}</strong> (Chief Actuary) is
            accountable until it is reassigned.
          </p>
        ) : (
          <p className="text-sm text-muted">{rule.owner.title}</p>
        )}
        <dl className="grid grid-cols-2 gap-2 text-sm">
          <dt className="text-muted">Created</dt>
          <dd className="num">{formatDate(rule.created_on)}</dd>
          <dt className="text-muted">Last renewed</dt>
          <dd className="num">{formatDate(rule.last_renewed_on)}</dd>
          <dt className="text-muted">Expires</dt>
          <dd className="num">{formatDate(rule.expiry_date)}</dd>
          <dt className="text-muted">Review period</dt>
          <dd>{rule.review_period_months} months</dd>
        </dl>
      </CardContent>
    </Card>
  )
}

function ReassignCard({ rule }: { rule: RuleDetail }) {
  const reassign = useReassign(rule.id)
  const options = rule.owner_candidates.filter((p) => p.id !== rule.owner.id)
  const [ownerId, setOwnerId] = useState(options.find((p) => p.id === 'U05')?.id ?? options[0]?.id ?? '')
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <UserRoundCogIcon aria-hidden className="size-4" /> Reassign owner
        </CardTitle>
        <CardDescription>Chief Actuary or admin: hand this rule to someone who can stand behind it.</CardDescription>
      </CardHeader>
      <CardContent className="flex gap-2">
        <NativeSelect aria-label="New owner" value={ownerId} onChange={(e) => setOwnerId(e.target.value)}>
          {options.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} · {p.title}
            </option>
          ))}
        </NativeSelect>
        <Button
          variant="secondary"
          disabled={!ownerId || reassign.isPending}
          onClick={() =>
            reassign.mutate(ownerId, {
              onSuccess: (d) => toast.success(`${rule.id} now belongs to ${d.owner.name}. They have been notified.`),
            })
          }
        >
          Assign
        </Button>
      </CardContent>
    </Card>
  )
}

function LapsedCard({ rule }: { rule: RuleDetail }) {
  const revive = useRevive(rule.id)
  const request = useRequestRevival(rule.id)
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [months, setMonths] = useState(Math.min(3, rule.permissions.max_months))
  const canRevive = rule.permissions.can_revive
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">This rule has lapsed</CardTitle>
        <CardDescription>
          It stopped applying on {formatDate(rule.lapsed_on)}. Lapsed is not deleted: it can come back with a reason.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <Button variant="secondary" className="w-full" onClick={() => setOpen(true)}>
          <RotateCcwIcon /> {canRevive ? 'Restore rule' : 'Request revival'}
        </Button>
      </CardContent>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogTitle>{canRevive ? `Restore ${rule.id}` : `Ask to restore ${rule.id}`}</DialogTitle>
          <DialogDescription>
            {canRevive
              ? 'Say what changed. The rule applies again until the new expiry date.'
              : `${rule.accountable.name} will be notified and decides.`}
          </DialogDescription>
          <Field label="Reason" htmlFor="revive-reason" hint="At least 20 characters.">
            <Textarea id="revive-reason" value={reason} onChange={(e) => setReason(e.target.value)} rows={4} />
          </Field>
          {canRevive && (
            <Field label="Restore for" htmlFor="revive-months">
              <NativeSelect id="revive-months" value={months} onChange={(e) => setMonths(Number(e.target.value))}>
                {Array.from({ length: rule.permissions.max_months }, (_, i) => i + 1).map((m) => (
                  <option key={m} value={m}>
                    {m} month{m === 1 ? '' : 's'}
                  </option>
                ))}
              </NativeSelect>
            </Field>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={reason.trim().length < 20 || revive.isPending || request.isPending}
              onClick={() =>
                canRevive
                  ? revive.mutate(
                      { reason, months },
                      {
                        onSuccess: () => {
                          setOpen(false)
                          toast.success(`${rule.id} is restored.`)
                        },
                      },
                    )
                  : request.mutate(reason, {
                      onSuccess: () => {
                        setOpen(false)
                        toast.success(`Request sent to ${rule.accountable.name}.`)
                      },
                    })
              }
            >
              {canRevive ? 'Restore' : 'Send request'}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  )
}

const FenceMap = lazy(() => import('@/components/graph/fence-map').then((m) => ({ default: m.FenceMap })))

export function RuleDetailView({
  rule,
  today,
  slots,
}: {
  rule: RuleDetail
  today: string
  slots?: {
    scorecardAi?: ReactNode
    fenceMap?: ReactNode
  }
}) {
  const [justification, setJustification] = useState('')
  const [aiCheck, setAiCheck] = useState<(AiCheck & { text: string }) | null>(null)
  const [lighter, setLighter] = useState<Lighter | null>(null)
  const lapsed = rule.display_status === 'lapsed'
  const meta = STATUS_META[rule.display_status]
  const pendingReview = rule.latest_review?.decision === 'pending' ? rule.latest_review : null
  return (
    <>
      <Button asChild variant="ghost" size="sm" className="-ml-2 mb-3 text-muted">
        <Link to="/rules">
          <ArrowLeftIcon /> All rules
        </Link>
      </Button>
      <header className="mb-6 flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <RuleId id={rule.id} className="text-sm" />
          <StatusPill status={rule.display_status} />
          <CountdownChip today={today} expiry={rule.expiry_date} status={rule.display_status} />
          <TierBadge tier={rule.tier} />
          {rule.is_orphan && rule.is_enforced && rule.display_status !== 'orphaned' && <OrphanBadge />}
          {rule.double_charge && <DoubleChargeBadge factor={rule.overlaps_glm_factor} />}
        </div>
        <h1 className={cn('text-[28px] font-semibold leading-tight tracking-tight', lapsed && 'lapsed-title text-muted')}>
          {rule.title}
        </h1>
        <p className="max-w-3xl text-[15px] text-muted">{rule.description}</p>
        <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
          <span className="inline-flex items-center gap-1.5">
            <IndianRupeeIcon aria-hidden className="size-4 text-muted" /> {rule.effect_label}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <ClockIcon aria-hidden className="size-4 text-muted" /> {rule.hours_lost_12m} h lost in 12 months
          </span>
          <span className="inline-flex items-center gap-1.5" style={{ color: meta.color }}>
            <meta.icon aria-hidden className="size-4" /> {meta.hint}
          </span>
        </p>
      </header>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <Tabs defaultValue="scorecard">
          <TabsList className="max-w-full overflow-x-auto overflow-y-hidden [scrollbar-width:none]">
            <TabsTrigger value="scorecard">
              <ScaleIcon /> Scorecard
            </TabsTrigger>
            {slots?.fenceMap && <TabsTrigger value="fence">Fence Map</TabsTrigger>}
            <TabsTrigger value="history">
              <HistoryIcon /> History
            </TabsTrigger>
            <TabsTrigger value="costs">
              <MessageSquareWarningIcon /> Cost reports
            </TabsTrigger>
            <TabsTrigger value="source">
              <FileTextIcon /> Source
            </TabsTrigger>
          </TabsList>
          <TabsContent value="scorecard">
            <Scorecard rule={rule} aiSlot={slots?.scorecardAi ?? <ScorecardAi rule={rule} />} />
          </TabsContent>
          {slots?.fenceMap && <TabsContent value="fence">{slots.fenceMap}</TabsContent>}
          <TabsContent value="history">
            <History id={rule.id} />
          </TabsContent>
          <TabsContent value="costs">
            <CostReports id={rule.id} />
          </TabsContent>
          <TabsContent value="source">
            <Source rule={rule} />
          </TabsContent>
        </Tabs>

        <aside className="grid content-start gap-4">
          <OwnerCard rule={rule} />
          {pendingReview && (
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Pending justification</CardTitle>
                <CardDescription>
                  {pendingReview.reviewer.name} · {formatDate(pendingReview.submitted_on)}
                  {pendingReview.ai_grade && ` · AI grade: ${pendingReview.ai_grade.replace('_', ' ')}`}
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-2 text-sm">
                <p className="italic">"{pendingReview.justification}"</p>
                {pendingReview.ai_feedback && <p className="text-muted">{pendingReview.ai_feedback}</p>}
              </CardContent>
            </Card>
          )}
          {rule.permissions.can_decide && (
            <DecidePanel
              key={lighter?.proposal_title ?? 'own'}
              rule={rule}
              today={today}
              justification={justification}
              onJustificationChange={setJustification}
              aiCheck={aiCheck?.text === justification ? aiCheck : null}
              aiSlot={
                <DecideAi
                  rule={rule}
                  justification={justification}
                  onCheck={(c) => setAiCheck({ ...c, text: justification })}
                  onLighter={setLighter}
                />
              }
              openLighter={lighter !== null}
              lighterDefault={
                lighter
                  ? {
                      description: `${lighter.proposal_title}. ${lighter.protection_kept}`,
                      effect_value: lighter.new_effect_value,
                      scope: lighter.new_scope,
                    }
                  : { description: rule.latest_review?.lighter_proposal ?? null }
              }
            />
          )}
          {rule.permissions.can_reassign && <ReassignCard rule={rule} />}
          {lapsed && <LapsedCard rule={rule} />}
          {rule.permissions.can_report_cost && (
            <Button asChild variant="secondary">
              <Link to={`/report?rule=${rule.id}`}>
                <MessageSquareWarningIcon /> Report what this rule cost you
              </Link>
            </Button>
          )}
        </aside>
      </div>
    </>
  )
}

export function Component() {
  const { id = '' } = useParams()
  const { data: rule, isPending, isError, error } = useRule(id)
  const { data: today } = useToday()
  if (isError)
    return (
      <EmptyState
        icon={FileTextIcon}
        title={`Rule ${id} not found`}
        description={error.message}
        action={
          <Button asChild variant="secondary">
            <Link to="/rules">Back to rules</Link>
          </Button>
        }
      />
    )
  if (isPending || !today)
    return (
      <div className="grid gap-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-10 w-full max-w-2xl" />
        <div className="grid gap-6 xl:grid-cols-[1fr_360px]">
          <Skeleton className="h-96 rounded-xl" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      </div>
    )
  return (
    <RuleDetailView
      key={rule.id}
      rule={rule}
      today={today.today}
      slots={{
        fenceMap: (
          <Suspense fallback={<Skeleton className="h-[520px] rounded-xl" />}>
            <FenceMap ruleId={rule.id} />
          </Suspense>
        ),
      }}
    />
  )
}
