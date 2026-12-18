import { useMutation } from '@tanstack/react-query'
import { Loader2Icon, SparklesIcon } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { api } from '@/lib/api'
import type { ReportDraft } from '@/routes/report'
import { AiCaption, AiPanel } from './shared'

/** Plain English → filled-in report form. Nothing is saved until the user presses Save. */
export function ReportAi({ apply }: { apply: (d: Partial<ReportDraft>) => void }) {
  const [text, setText] = useState('')
  const parse = useMutation({
    mutationFn: (t: string) => api.post('/api/ai/cost-report/parse', { body: { text: t } }),
    onSuccess: (r, t) =>
      apply({
        rule_id: r.rules[0]?.id ?? '',
        hours_lost: r.hours_lost ? String(r.hours_lost) : '',
        deal_value_lost: r.deal_value_lost ? String(r.deal_value_lost) : '',
        quote_id: r.quote_id ?? '',
        note: t.slice(0, 1000),
        source: 'ai_parsed',
      }),
  })
  const r = parse.data
  return (
    <AiPanel title="Say it in plain English">
      <Field label="What happened?" htmlFor="plain-report">
        <Textarea
          id="plain-report"
          rows={3}
          maxLength={4000}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Lost Kestrel Payments renewal, we were 28% above competitor, spent 3 hrs on exception."
        />
      </Field>
      <Button
        className="w-fit"
        size="sm"
        disabled={text.trim().length < 5 || parse.isPending}
        onClick={() => parse.mutate(text.trim())}
      >
        {parse.isPending ? <Loader2Icon className="animate-spin" /> : <SparklesIcon />} Fill in the form
      </Button>
      {r && (
        <div className="grid gap-2 text-sm" aria-live="polite">
          <p>
            {r.summary} <span className="text-muted">({Math.round(r.confidence * 100)}% sure)</span>
          </p>
          {r.rules.length === 0 && <p>No matching rule found. Pick one in the form below.</p>}
          {r.rules.length > 1 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-muted">Matching rules:</span>
              {r.rules.map((x) => (
                <button key={x.id} type="button" className="chip-cite" title={x.title} onClick={() => apply({ rule_id: x.id })}>
                  {x.id}
                </button>
              ))}
            </div>
          )}
          <AiCaption />
        </div>
      )}
    </AiPanel>
  )
}
