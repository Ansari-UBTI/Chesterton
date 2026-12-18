import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { SaveIcon, SettingsIcon } from 'lucide-react'
import { toast } from 'sonner'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { api, type Schemas } from '@/lib/api'

const KEY = ['admin', 'settings'] as const
const PRICES = [
  ['input_usd_per_1m', 'Input'],
  ['cached_input_usd_per_1m', 'Cached input'],
  ['output_usd_per_1m', 'Output'],
] as const

export function Component() {
  const qc = useQueryClient()
  const { data, isError, error } = useQuery({ queryKey: KEY, queryFn: ({ signal }) => api.get('/api/admin/settings', { signal }) })
  const save = useMutation({
    mutationFn: (body: Schemas['SettingsIn']) => api.put('/api/admin/settings', { body }),
    onSuccess: async (r) => {
      qc.setQueryData(KEY, r)
      await qc.invalidateQueries({ queryKey: ['admin', 'usage'] })
      toast.success('Settings saved.')
    },
  })
  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="Settings"
        description="Copy the current prices from the Azure OpenAI pricing page. Costs are worked out for calls made after you save."
      />
      {isError && <EmptyState icon={SettingsIcon} title="Settings could not be loaded" description={error.message} />}
      {!data && !isError && <Skeleton className="h-64 max-w-3xl rounded-xl" />}
      {data && (
        <form
          className="grid max-w-3xl gap-6"
          onSubmit={(e) => {
            e.preventDefault()
            const form = new FormData(e.currentTarget)
            const num = (name: string) => {
              const v = form.get(name)
              return typeof v === 'string' && v !== '' ? Number(v) : null
            }
            save.mutate({
              usd_inr_rate: num('inr'),
              models: data.models.map((m) => ({
                model: m.model,
                input_usd_per_1m: num(`${m.model}.input_usd_per_1m`),
                cached_input_usd_per_1m: num(`${m.model}.cached_input_usd_per_1m`),
                output_usd_per_1m: num(`${m.model}.output_usd_per_1m`),
              })),
            })
          }}
        >
          {data.models.map((m) => (
            <Card key={m.model}>
              <CardHeader>
                <CardTitle className="font-mono text-sm">{m.model}</CardTitle>
                <CardDescription>US dollars per 1 million tokens</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-4 sm:grid-cols-3">
                {PRICES.filter(([k]) => m.kind === 'chat' || k === 'input_usd_per_1m').map(([k, label]) => (
                  <Field key={k} label={label} htmlFor={`${m.model}.${k}`}>
                    <Input id={`${m.model}.${k}`} name={`${m.model}.${k}`} type="number" min="0" step="0.0001" defaultValue={m[k] ?? ''} placeholder="Not set" />
                  </Field>
                ))}
              </CardContent>
            </Card>
          ))}
          <Card>
            <CardHeader>
              <CardTitle>Exchange rate</CardTitle>
            </CardHeader>
            <CardContent>
              <Field label="Rupees per US dollar" htmlFor="inr" hint="Leave empty to hide rupee costs." className="max-w-48">
                <Input id="inr" name="inr" type="number" min="0.01" step="0.01" defaultValue={data.usd_inr_rate ?? ''} placeholder="Not set" />
              </Field>
            </CardContent>
          </Card>
          <Button type="submit" className="w-fit" disabled={save.isPending}>
            <SaveIcon /> Save settings
          </Button>
        </form>
      )}
    </>
  )
}
