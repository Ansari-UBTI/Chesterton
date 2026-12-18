import { CheckCircle2Icon, MessageSquareWarningIcon, SendIcon } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ReportAi } from '@/components/ai/report-ai'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { RuleId } from '@/components/rules/badges'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, NativeSelect, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDate, formatINR } from '@/lib/format'
import { useCreateReport, useMyReports, useReportOptions } from '@/lib/hooks'

export interface ReportDraft {
  rule_id: string
  hours_lost: string
  deal_value_lost: string
  quote_id: string
  note: string
  source: 'form' | 'ai_parsed'
}

const EMPTY: ReportDraft = { rule_id: '', hours_lost: '', deal_value_lost: '', quote_id: '', note: '', source: 'form' }

export function ReportForm({ draft, onChange, onSaved }: { draft: ReportDraft; onChange: (d: ReportDraft) => void; onSaved: () => void }) {
  const { data: options, isPending } = useReportOptions()
  const create = useCreateReport()
  const hours = Number(draft.hours_lost || 0)
  const deal = Number(draft.deal_value_lost || 0)
  const valid = Boolean(draft.rule_id) && (hours > 0 || deal > 0) && hours >= 0 && deal >= 0
  const set = (patch: Partial<ReportDraft>) => onChange({ ...draft, ...patch })

  if (isPending || !options) return <Skeleton className="h-80 rounded-xl" />
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        if (!valid) return
        create.mutate(
          {
            rule_id: draft.rule_id,
            hours_lost: hours,
            deal_value_lost: deal,
            quote_id: draft.quote_id || null,
            note: draft.note || null,
            source: draft.source,
          },
          {
            onSuccess: (r) => {
              toast.success(`Thanks. ${r.hours_lost} h on ${r.rule_id} recorded.`, {
                description: 'It now counts in the rule’s scorecard.',
              })
              onSaved()
            },
          },
        )
      }}
    >
      <Field label="Which rule?" htmlFor="rule">
        <NativeSelect id="rule" required value={draft.rule_id} onChange={(e) => set({ rule_id: e.target.value })}>
          <option value="">Choose a rule in force</option>
          {options.rules.map((r) => (
            <option key={r.id} value={r.id}>
              {r.id} · {r.title}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Hours lost" htmlFor="hours" hint="Time spent because of this rule.">
          <Input id="hours" type="number" min="0" max="500" step="0.5" inputMode="decimal" value={draft.hours_lost} onChange={(e) => set({ hours_lost: e.target.value })} />
        </Field>
        <Field label="Deal value lost (₹)" htmlFor="deal" hint={deal > 0 ? formatINR(deal, { style: 'full' }) : 'Premium of a deal you lost, if any.'}>
          <Input id="deal" type="number" min="0" step="1000" inputMode="numeric" value={draft.deal_value_lost} onChange={(e) => set({ deal_value_lost: e.target.value })} />
        </Field>
      </div>
      <Field label="Related quote (optional)" htmlFor="quote">
        <NativeSelect id="quote" value={draft.quote_id} onChange={(e) => set({ quote_id: e.target.value })}>
          <option value="">No specific quote</option>
          {options.quotes.map((q) => (
            <option key={q.id} value={q.id}>
              {q.id} · {q.tenant_name} · {formatDate(q.quote_date)} · {q.outcome}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="What happened?" htmlFor="note">
        <Textarea id="note" rows={3} maxLength={1000} value={draft.note} onChange={(e) => set({ note: e.target.value })} placeholder="e.g. Client chose a cheaper quote; the flood loading added ₹38,000." />
      </Field>
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs text-muted">{draft.source === 'ai_parsed' ? 'Filled in by AI from your text. Check before saving.' : 'Saved against today’s simulated date.'}</p>
        <Button type="submit" disabled={!valid || create.isPending}>
          <SendIcon /> Save report
        </Button>
      </div>
    </form>
  )
}

function MyReports() {
  const { data, isPending } = useMyReports()
  if (isPending) return <Skeleton className="h-64 rounded-xl" />
  if (!data?.length)
    return <EmptyState icon={MessageSquareWarningIcon} title="No reports yet" description="Your reports show up here and feed each rule’s scorecard." />
  return (
    <ul className="grid gap-2">
      {data.slice(0, 15).map((r) => (
        <li key={r.id} className="rounded-lg border border-border p-3">
          <div className="flex items-center justify-between gap-2">
            <Link to={`/rules/${r.rule_id}`} className="flex min-w-0 items-center gap-2 text-sm font-medium hover:text-brand">
              <RuleId id={r.rule_id} /> <span className="truncate">{r.rule_title}</span>
            </Link>
            <span className="num shrink-0 text-xs text-muted">{formatDate(r.report_date)}</span>
          </div>
          <p className="num mt-1 text-xs text-muted">
            {r.hours_lost} h{r.deal_value_lost ? ` · ${formatINR(r.deal_value_lost)} deal lost` : ''}
            {r.quote_id ? ` · ${r.quote_id}` : ''}
            {r.source === 'ai_parsed' ? ' · AI-parsed' : ''}
          </p>
          {r.note && <p className="mt-1 line-clamp-2 text-sm">{r.note}</p>}
        </li>
      ))}
    </ul>
  )
}

export function ReportPage({ aiSlot }: { aiSlot?: (apply: (d: Partial<ReportDraft>) => void) => ReactNode }) {
  const [params] = useSearchParams()
  const [draft, setDraft] = useState<ReportDraft>({ ...EMPTY, rule_id: params.get('rule') ?? '' })
  const [savedCount, setSavedCount] = useState(0)

  return (
    <>
      <PageHeader
        eyebrow="Cost reporting"
        title="Report what a rule cost you"
        description="Lost a deal, waited for a survey, chased a signature? Every report goes into the rule’s scorecard, which its owner sees before deciding."
      />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <div className="grid content-start gap-4">
          {aiSlot?.((d) => setDraft((cur) => ({ ...cur, ...d })))}
          <Card>
            <CardHeader>
              <CardTitle>Report form</CardTitle>
              <CardDescription>Pick the rule and tell us the hours or the deal you lost.</CardDescription>
            </CardHeader>
            <CardContent>
              <ReportForm
                key={savedCount}
                draft={draft}
                onChange={setDraft}
                onSaved={() => {
                  setDraft(EMPTY)
                  setSavedCount((c) => c + 1)
                }}
              />
            </CardContent>
          </Card>
        </div>
        <Card className="content-start">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CheckCircle2Icon aria-hidden className="size-4 text-status-active" /> My reports
            </CardTitle>
            <CardDescription>Most recent first.</CardDescription>
          </CardHeader>
          <CardContent>
            <MyReports />
          </CardContent>
        </Card>
      </div>
    </>
  )
}

export function Component() {
  const [params] = useSearchParams()
  return <ReportPage key={params.get('rule') ?? ''} aiSlot={(apply) => <ReportAi apply={apply} />} />
}
