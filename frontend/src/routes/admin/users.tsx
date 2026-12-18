import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { PlusIcon, UsersIcon } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input, NativeSelect } from '@/components/ui/input'
import { Field } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { api, type Schemas } from '@/lib/api'

const KEY = ['admin', 'users'] as const

function PersonaOptions({ personas }: { personas: Schemas['PersonaOut'][] }) {
  return personas.map((p) => (
    <option key={p.id} value={p.id}>
      {p.name} · {p.title} ({p.role})
    </option>
  ))
}

export function Component() {
  const qc = useQueryClient()
  const { data, isError, error } = useQuery({ queryKey: KEY, queryFn: ({ signal }) => api.get('/api/admin/users', { signal }) })
  const [email, setEmail] = useState('')
  const [person, setPerson] = useState('U01')
  const save = useMutation({
    mutationFn: (body: Schemas['IdentityIn']) => api.put('/api/admin/users', { body }),
    onSuccess: (r, v) => {
      qc.setQueryData(KEY, r)
      toast.success(`${v.email} now signs in as ${r.personas.find((p) => p.id === v.user_id)?.name ?? v.user_id}.`)
    },
  })
  return (
    <>
      <PageHeader eyebrow="Admin" title="Users & roles" description="Choose who each Microsoft account acts as. The person decides the role: staff, owner or admin." />
      {isError && <EmptyState icon={UsersIcon} title="Users could not be loaded" description={error.message} />}
      {!data && !isError && <Skeleton className="h-64 rounded-xl" />}
      {data && (
        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
          <Card>
            <CardHeader>
              <CardTitle>Sign-in accounts</CardTitle>
              <CardDescription>Changes apply the next time that person loads a page.</CardDescription>
            </CardHeader>
            <CardContent>
              {data.identities.length === 0 && <p className="text-sm text-muted">Nobody has signed in yet.</p>}
              <ul className="divide-y divide-border">
                {data.identities.map((i) => (
                  <li key={i.email} className="grid items-center gap-2 py-3 sm:grid-cols-[1fr_20rem]">
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{i.display_name ?? i.email}</span>
                      <span className="block truncate text-xs text-muted">
                        {i.email} · {i.last_login_at ? `last seen ${new Date(i.last_login_at).toLocaleString('en-IN')}` : 'not signed in yet'}
                      </span>
                    </span>
                    <NativeSelect
                      aria-label={`Person for ${i.email}`}
                      value={i.user_id}
                      disabled={save.isPending}
                      onChange={(e) => save.mutate({ email: i.email, user_id: e.target.value })}
                    >
                      <PersonaOptions personas={data.personas} />
                    </NativeSelect>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Add a teammate</CardTitle>
              <CardDescription>Set their role before they first sign in.</CardDescription>
            </CardHeader>
            <CardContent>
              <form
                className="grid gap-4"
                onSubmit={(e) => {
                  e.preventDefault()
                  save.mutate({ email, user_id: person }, { onSuccess: () => setEmail('') })
                }}
              >
                <Field label="Microsoft email" htmlFor="new-email">
                  <Input id="new-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
                </Field>
                <Field label="Acts as" htmlFor="new-person">
                  <NativeSelect id="new-person" value={person} onChange={(e) => setPerson(e.target.value)}>
                    <PersonaOptions personas={data.personas} />
                  </NativeSelect>
                </Field>
                <Button type="submit" disabled={save.isPending}>
                  <PlusIcon /> Add
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}
    </>
  )
}
