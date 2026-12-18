import { CheckIcon, CircleSlashIcon, FeatherIcon, RefreshCwIcon, SaveIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { Input, NativeSelect, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import type { DecisionInput, RuleDetail } from '@/lib/api'
import { addMonthsISO, formatDate } from '@/lib/format'
import { useDecision } from '@/lib/hooks'
import { cn } from '@/lib/utils'

export const MIN_JUSTIFICATION = 40

type Kind = DecisionInput['kind']

export interface AiCheck {
  grade: 'strong' | 'weak' | 'missing_evidence'
  feedback: string
}

const CONSEQUENCE: Record<Exclude<Kind, 'justify'>, (r: RuleDetail, until: string) => string> = {
  renew: (r, until) => `${r.id} stays in force until ${formatDate(until)}. It will come back to you for review then.`,
  lighten: (r, until) =>
    `${r.id} is replaced by the lighter version you describe and stays in force until ${formatDate(until)}.`,
  let_lapse: (r) =>
    `${r.id} stops applying to quotes today. It stays on record and can be restored later with a reason.`,
}

export function DecidePanel({
  rule,
  today,
  aiSlot,
  aiCheck,
  justification,
  onJustificationChange,
  lighterDefault,
  openLighter = false,
}: {
  rule: RuleDetail
  today: string
  aiSlot?: React.ReactNode
  aiCheck?: AiCheck | null
  justification: string
  onJustificationChange: (v: string) => void
  lighterDefault?: { description?: string | null; effect_value?: number | null; scope?: Record<string, unknown> }
  /** Open the Lighten dialog straight away (after "Use this" on an AI suggestion). */
  openLighter?: boolean
}) {
  const decision = useDecision(rule.id)
  const max = rule.permissions.max_months
  const [months, setMonths] = useState(Math.min(max, 6))
  const [lighterOpen, setLighterOpen] = useState(openLighter)
  const [lighterText, setLighterText] = useState(lighterDefault?.description ?? '')
  const [lighterValue, setLighterValue] = useState<string>(
    lighterDefault?.effect_value != null ? String(lighterDefault.effect_value) : rule.effect_value != null ? String(rule.effect_value) : '',
  )
  const [confirm, setConfirm] = useState<Exclude<Kind, 'justify'> | null>(null)
  const length = justification.trim().length
  const enough = length >= MIN_JUSTIFICATION
  const until = addMonthsISO(today, months)

  const submit = (kind: Kind) => {
    const body: DecisionInput = {
      kind,
      justification,
      months: kind === 'renew' || kind === 'lighten' ? months : null,
      lighter:
        kind === 'lighten'
          ? { description: lighterText || null, effect_value: lighterValue === '' ? null : Number(lighterValue), scope: lighterDefault?.scope ?? null }
          : null,
      ai_grade: aiCheck?.grade ?? null,
      ai_feedback: aiCheck?.feedback ?? null,
    }
    decision.mutate(body, {
      onSuccess: () => {
        setConfirm(null)
        setLighterOpen(false)
        const copy: Record<Kind, string> = {
          justify: 'Justification saved. Decide before the rule expires.',
          renew: `${rule.id} renewed until ${formatDate(until)}.`,
          lighten: `${rule.id} lightened and renewed until ${formatDate(until)}.`,
          let_lapse: `${rule.id} has lapsed. Its history stays on record.`,
        }
        toast.success(copy[kind])
      },
    })
  }

  return (
    <Card data-testid="decide-panel">
      <CardHeader>
        <CardTitle>Justify &amp; decide</CardTitle>
        <CardDescription>
          {rule.status === 'escalated'
            ? 'Escalated critical rule: renew it with evidence, lighten it, or let it lapse.'
            : `Stand behind ${rule.id} before ${formatDate(rule.expiry_date)}, or it ${rule.tier === 'critical' ? 'escalates' : 'lapses'}.`}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <Field
          label="Why is this rule still needed?"
          htmlFor="justification"
          hint={
            <span className={cn('num', !enough && length > 0 && 'text-status-overdue')}>
              {length}/{MIN_JUSTIFICATION} characters minimum. Cite current evidence, cost and model overlap.
            </span>
          }
        >
          <Textarea
            id="justification"
            value={justification}
            onChange={(e) => onJustificationChange(e.target.value)}
            rows={5}
            maxLength={4000}
            placeholder="e.g. Four LPG kitchen fires since 2025; the GLM has no LPG variable; the loading adds ₹4 L/yr on 3 tenants."
          />
        </Field>
        {aiSlot}
        <Field label="Renew for" htmlFor="months" hint={`At most ${max} months (review period).`}>
          <NativeSelect id="months" value={months} onChange={(e) => setMonths(Number(e.target.value))}>
            {Array.from({ length: max }, (_, i) => i + 1).map((m) => (
              <option key={m} value={m}>
                {m} month{m === 1 ? '' : 's'} (until {formatDate(addMonthsISO(today, m))})
              </option>
            ))}
          </NativeSelect>
        </Field>
        <div className="grid gap-2">
          <Button disabled={!enough || decision.isPending} onClick={() => setConfirm('renew')}>
            <RefreshCwIcon /> Renew
          </Button>
          <div className="grid grid-cols-2 gap-2">
            <Button variant="secondary" disabled={!enough || decision.isPending} onClick={() => setLighterOpen(true)}>
              <FeatherIcon /> Lighten
            </Button>
            <Button variant="destructive-outline" disabled={decision.isPending} onClick={() => setConfirm('let_lapse')}>
              <CircleSlashIcon /> Let lapse
            </Button>
          </div>
          <Button variant="ghost" size="sm" disabled={!enough || decision.isPending} onClick={() => submit('justify')}>
            <SaveIcon /> Save justification, decide later
          </Button>
        </div>
        <p className="text-xs text-muted">AI grades are advice only. Your decision is what counts.</p>
      </CardContent>

      <Dialog open={lighterOpen} onOpenChange={setLighterOpen}>
        <DialogContent className="max-w-xl">
          <DialogTitle>Lighten {rule.id}</DialogTitle>
          <DialogDescription>Keep the protection that still matters, drop the rest. You can edit every field.</DialogDescription>
          <Field label="Lighter version" htmlFor="lighter-text">
            <Textarea id="lighter-text" value={lighterText} onChange={(e) => setLighterText(e.target.value)} rows={4} />
          </Field>
          {rule.effect_value != null && (
            <Field label={`New effect value (now ${rule.effect_value})`} htmlFor="lighter-value" hint={rule.effect_label}>
              <Input
                id="lighter-value"
                type="number"
                step="0.01"
                min="0"
                value={lighterValue}
                onChange={(e) => setLighterValue(e.target.value)}
              />
            </Field>
          )}
          <p className="rounded-lg bg-surface-2 p-3 text-sm text-muted">{CONSEQUENCE.lighten(rule, until)}</p>
          {!enough && (
            <p className="text-sm text-status-overdue">Write your reason first (at least {MIN_JUSTIFICATION} characters) in the panel.</p>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setLighterOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!enough || !lighterText.trim() || decision.isPending} onClick={() => submit('lighten')}>
              <CheckIcon /> Lighten and renew
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={confirm !== null} onOpenChange={(o) => !o && setConfirm(null)}>
        <DialogContent>
          <DialogTitle>{confirm === 'let_lapse' ? `Let ${rule.id} lapse?` : `Renew ${rule.id}?`}</DialogTitle>
          <DialogDescription>{confirm ? CONSEQUENCE[confirm](rule, until) : ''}</DialogDescription>
          {aiCheck && confirm === 'renew' && aiCheck.grade !== 'strong' && (
            <p className="rounded-lg border border-status-expiring/40 bg-status-expiring/10 p-3 text-sm">
              The AI graded this reason <strong>{aiCheck.grade.replace('_', ' ')}</strong>. You can still renew; it will
              show as "renewed with a weak reason" on the dashboard.
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setConfirm(null)}>
              Cancel
            </Button>
            <Button
              variant={confirm === 'let_lapse' ? 'destructive' : 'default'}
              disabled={decision.isPending}
              onClick={() => confirm && submit(confirm)}
            >
              {confirm === 'let_lapse' ? 'Let it lapse' : 'Renew'}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  )
}
