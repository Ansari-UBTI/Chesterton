import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FileSearchIcon, Loader2Icon, SparklesIcon } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { AiCaption } from '@/components/ai/shared'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, NativeSelect, Textarea } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { api, apiFetch, type Schemas } from '@/lib/api'
import { invalidateRuleState, usePeople } from '@/lib/hooks'

type Found = Schemas['RuleFinderOut']
type Candidate = Schemas['RuleCandidateOut'] & { include: boolean; owner: string }

export function Component() {
  const [text, setText] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [doc, setDoc] = useState<{ title: string; body: string } | null>(null)
  const [items, setItems] = useState<Candidate[]>([])
  const people = usePeople()
  const qc = useQueryClient()
  const navigate = useNavigate()

  const find = useMutation({
    mutationFn: async () => {
      const form = new FormData()
      if (file) form.set('file', file)
      else form.set('text', text)
      const res = await apiFetch('/api/ai/rule-finder', { method: 'POST', body: form })
      return (await res.json()) as Found
    },
    onSuccess: (r) => {
      setDoc({ title: r.document_title, body: r.document_body })
      setItems(r.candidates.map((c) => ({ ...c, include: true, owner: c.suggested_owner_id ?? '' })))
    },
  })
  const chosen = items.filter((i) => i.include)
  const save = useMutation({
    mutationFn: (document: { title: string; body: string }) =>
      api.post('/api/rules/import', {
        body: {
          document,
          rules: chosen.map((c) => ({
            title: c.title,
            description: c.description,
            rule_type: c.rule_type,
            tier: c.tier,
            effect_type: c.effect_type,
            effect_value: c.effect_value,
            scope: c.scope,
            owner_user_id: c.owner || null,
            original_reason: c.original_reason,
            review_period_months: c.review_period_months,
            expiry_date: c.suggested_expiry,
          })),
        },
      }),
    onSuccess: async (r) => {
      toast.success(`${r.rule_ids.join(', ')} created`, { description: `The memo is stored as ${r.document_id}.` })
      await invalidateRuleState(qc)
      void navigate(r.rule_ids.length === 1 ? `/rules/${r.rule_ids[0] ?? ''}` : '/rules')
    },
  })
  const set = (i: number, patch: Partial<Candidate>) =>
    setItems((all) => all.map((c, j) => (j === i ? { ...c, ...patch } : c)))
  const ready =
    chosen.length > 0 &&
    chosen.every((c) => c.owner && c.original_reason.trim() && c.suggested_expiry && c.title.trim().length > 2)

  return (
    <>
      <PageHeader
        eyebrow="Rule Finder"
        title="Find rules hiding in old memos"
        description="Paste or upload a memo. The AI pulls out the rules; you confirm the owner, reason and expiry before anything is created."
      />
      <div className="grid items-start gap-6 xl:grid-cols-[400px_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>The memo</CardTitle>
            <CardDescription>.txt, .md or .pdf, up to 5 MB.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4">
            <Field label="Upload a file" htmlFor="memo-file">
              <Input
                id="memo-file"
                type="file"
                accept=".txt,.md,.pdf"
                className="h-auto py-2 file:mr-3 file:rounded-md file:border-0 file:bg-surface-2 file:px-2 file:py-1 file:text-ink"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </Field>
            <Field label="Or paste the text" htmlFor="memo-text">
              <Textarea
                id="memo-text"
                rows={10}
                maxLength={40000}
                disabled={file !== null}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </Field>
            <Button disabled={(!file && text.trim().length < 40) || find.isPending} onClick={() => find.mutate()}>
              {find.isPending ? <Loader2Icon className="animate-spin" /> : <SparklesIcon />}
              {find.isPending ? 'Reading the memo…' : 'Find rules'}
            </Button>
          </CardContent>
        </Card>

        <div className="grid gap-4">
          {!doc && (
            <EmptyState
              icon={FileSearchIcon}
              title="No memo read yet"
              description="The rules found in the memo appear here for you to check and edit."
            />
          )}
          {doc && items.length === 0 && (
            <EmptyState icon={FileSearchIcon} title="No rules found" description="The AI found no pricing or process rule in this text." />
          )}
          {items.map((c, i) => (
            <Card key={i} className={c.include ? '' : 'opacity-60'} data-testid="candidate">
              <CardContent className="grid gap-4 p-5">
                <div className="flex items-center justify-between gap-3">
                  <label className="flex items-center gap-2 text-sm font-medium">
                    <input
                      type="checkbox"
                      className="size-4 accent-brand"
                      checked={c.include}
                      onChange={(e) => set(i, { include: e.target.checked })}
                    />
                    Create this rule
                  </label>
                  <span className="num text-xs text-muted">{Math.round(c.confidence * 100)}% sure</span>
                </div>
                <Field label="Title" htmlFor={`t${i}`}>
                  <Input id={`t${i}`} value={c.title} maxLength={200} onChange={(e) => set(i, { title: e.target.value })} />
                </Field>
                <Field label="What it does" htmlFor={`d${i}`}>
                  <Textarea
                    id={`d${i}`}
                    className="min-h-16"
                    value={c.description}
                    onChange={(e) => set(i, { description: e.target.value })}
                  />
                </Field>
                <Field label="Reason" htmlFor={`r${i}`} hint={`From the memo: “${c.evidence_quote}”`}>
                  <Textarea
                    id={`r${i}`}
                    className="min-h-16"
                    value={c.original_reason}
                    onChange={(e) => set(i, { original_reason: e.target.value })}
                  />
                </Field>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <Field label="Owner" htmlFor={`o${i}`}>
                    <NativeSelect
                      id={`o${i}`}
                      value={c.owner}
                      aria-invalid={c.include && !c.owner}
                      onChange={(e) => set(i, { owner: e.target.value })}
                    >
                      <option value="">Choose an owner</option>
                      {people.data
                        ?.filter((p) => p.status === 'active' && p.role !== 'staff')
                        .map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name}
                          </option>
                        ))}
                    </NativeSelect>
                  </Field>
                  <Field label="Expires on" htmlFor={`e${i}`}>
                    <Input
                      id={`e${i}`}
                      type="date"
                      value={c.suggested_expiry}
                      onChange={(e) => set(i, { suggested_expiry: e.target.value })}
                    />
                  </Field>
                  <Field label="Tier" htmlFor={`k${i}`}>
                    <NativeSelect
                      id={`k${i}`}
                      value={c.tier}
                      onChange={(e) => set(i, { tier: e.target.value as Candidate['tier'] })}
                    >
                      <option value="critical">Critical</option>
                      <option value="standard">Standard</option>
                      <option value="light">Light</option>
                    </NativeSelect>
                  </Field>
                  <Field label="Effect value" htmlFor={`v${i}`} hint={c.effect_type.replace(/_/g, ' ')}>
                    <Input
                      id={`v${i}`}
                      type="number"
                      step="0.01"
                      value={c.effect_value ?? ''}
                      onChange={(e) => set(i, { effect_value: e.target.value === '' ? null : Number(e.target.value) })}
                    />
                  </Field>
                </div>
                {c.unknown_scope_keys.length > 0 && (
                  <p className="rounded-lg border border-status-expiring/40 bg-status-expiring/10 p-3 text-sm">
                    The pricing engine doesn't know “{c.unknown_scope_keys.join(', ')}” yet, so this rule is registered but
                    won't change prices.
                  </p>
                )}
              </CardContent>
            </Card>
          ))}
          {doc && items.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <AiCaption />
              <Button disabled={!ready || save.isPending} onClick={() => save.mutate(doc)}>
                {save.isPending && <Loader2Icon className="animate-spin" />} Create {chosen.length} rule
                {chosen.length === 1 ? '' : 's'}
              </Button>
            </div>
          )}
        </div>
      </div>
    </>
  )
}
