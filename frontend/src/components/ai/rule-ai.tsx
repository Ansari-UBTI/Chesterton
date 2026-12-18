import { useMutation } from '@tanstack/react-query'
import { CheckIcon, FeatherIcon, Loader2Icon, SparklesIcon } from 'lucide-react'
import type { AiCheck } from '@/components/rules/decide-panel'
import { Button } from '@/components/ui/button'
import { api, type RuleDetail, type Schemas } from '@/lib/api'
import { formatINR } from '@/lib/format'
import { cn } from '@/lib/utils'
import { AiCaption, AiPanel } from './shared'

export type Lighter = Schemas['LighterOut']

const GRADE = {
  strong: { label: 'Strong reason', cls: 'border-status-active/40 bg-status-active/10' },
  weak: { label: 'Weak reason', cls: 'border-status-expiring/40 bg-status-expiring/10' },
  missing_evidence: { label: 'Missing evidence', cls: 'border-status-overdue/40 bg-status-overdue/10' },
} as const

/** "Check my reason" + "Lighter rule" inside Justify & decide. Advice only. */
export function DecideAi({
  rule,
  justification,
  onCheck,
  onLighter,
}: {
  rule: RuleDetail
  justification: string
  onCheck: (c: AiCheck) => void
  onLighter: (l: Lighter) => void
}) {
  const check = useMutation({
    mutationFn: (text: string) =>
      api.post('/api/rules/{rule_id}/ai/justification-check', {
        params: { rule_id: rule.id },
        body: { justification: text },
      }),
    onSuccess: (r) =>
      onCheck({ grade: r.grade, feedback: [...r.reasons, r.what_would_make_it_strong].filter(Boolean).join(' ') }),
  })
  const lighter = useMutation({
    mutationFn: () => api.post('/api/rules/{rule_id}/ai/lighter', { params: { rule_id: rule.id } }),
  })
  const result = check.variables === justification ? check.data : undefined
  const l = lighter.data
  return (
    <div className="grid gap-3">
      <div className="grid grid-cols-2 gap-2">
        <Button
          variant="secondary"
          size="sm"
          disabled={!justification.trim() || check.isPending}
          onClick={() => check.mutate(justification)}
        >
          {check.isPending ? <Loader2Icon className="animate-spin" /> : <SparklesIcon />} Check my reason
        </Button>
        <Button variant="secondary" size="sm" disabled={lighter.isPending} onClick={() => lighter.mutate()}>
          {lighter.isPending ? <Loader2Icon className="animate-spin" /> : <FeatherIcon />} Suggest lighter
        </Button>
      </div>
      <div aria-live="polite" className="grid gap-3 empty:hidden">
        {result && (
          <AiPanel title="Reason check">
            <span
              data-testid="ai-grade"
              className={cn('w-fit rounded-full border px-2.5 py-0.5 text-xs font-semibold', GRADE[result.grade].cls)}
            >
              {GRADE[result.grade].label}
            </span>
            <ul className="grid list-disc gap-1 pl-4 text-sm">
              {result.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
            {result.grade !== 'strong' && (
              <p className="text-sm">
                <strong>To make it strong:</strong> {result.what_would_make_it_strong}
              </p>
            )}
            <AiCaption />
          </AiPanel>
        )}
        {l && (
          <AiPanel title={l.proposal_title}>
            <p className="text-sm">{l.rationale}</p>
            <p className="text-sm">
              <strong>Protection kept:</strong> {l.protection_kept}
            </p>
            <dl className="num grid gap-1 rounded-lg bg-surface p-3 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Customers save (computed)</dt>
                <dd className="font-medium">{formatINR(l.saving_per_year)}/yr</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Tenants affected (computed)</dt>
                <dd className="font-medium">
                  {l.tenants_affected_now} → {l.tenants_affected_lighter}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Hours saved a quarter (AI estimate)</dt>
                <dd className="font-medium">{l.expected_hours_saved_per_quarter}</dd>
              </div>
            </dl>
            <Button size="sm" onClick={() => onLighter(l)}>
              <CheckIcon /> Use this, then edit
            </Button>
            <AiCaption />
          </AiPanel>
        )}
      </div>
    </div>
  )
}

/** Scorecard: double-charge explanation and the what-if story. Numbers come from the pricing engine. */
export function ScorecardAi({ rule }: { rule: RuleDetail }) {
  const explain = useMutation({
    mutationFn: async () => {
      const [charge, whatIf] = await Promise.all([
        rule.double_charge
          ? api.post('/api/rules/{rule_id}/ai/double-charge', { params: { rule_id: rule.id } })
          : Promise.resolve(null),
        api.post('/api/rules/{rule_id}/ai/what-if', { params: { rule_id: rule.id } }),
      ])
      return { charge: charge?.text ?? null, whatIf }
    },
  })
  const d = explain.data
  return (
    <AiPanel title="AI explanation">
      {!d && (
        <>
          <p className="text-sm text-muted">What does this scorecard mean, and what changes if {rule.id} lapses?</p>
          <Button size="sm" variant="secondary" className="w-fit" disabled={explain.isPending} onClick={() => explain.mutate()}>
            {explain.isPending ? <Loader2Icon className="animate-spin" /> : <SparklesIcon />}
            {explain.isPending ? 'Reading the numbers…' : 'Explain this scorecard'}
          </Button>
        </>
      )}
      {d && (
        <div className="grid gap-3 text-sm leading-relaxed" aria-live="polite">
          {d.charge && <p>{d.charge}</p>}
          {d.whatIf.narrative && <p>{d.whatIf.narrative}</p>}
          <dl className="num grid gap-2 sm:grid-cols-3">
            {(
              [
                ['Premium removed', `${formatINR(d.whatIf.premium_removed_per_year)}/yr`],
                ['Tenants affected', String(d.whatIf.tenants_affected)],
                ['Hours freed', `${Math.round(d.whatIf.hours_per_year)} h/yr`],
              ] as const
            ).map(([k, v]) => (
              <div key={k} className="rounded-lg bg-surface p-3">
                <dt className="text-xs text-muted">{k} if it lapsed</dt>
                <dd className="mt-0.5 text-base font-semibold">{v}</dd>
              </div>
            ))}
          </dl>
          <AiCaption />
        </div>
      )}
    </AiPanel>
  )
}
