import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { PlusIcon, UserPlusIcon, UsersIcon } from 'lucide-react'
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

type Persona = Schemas['PersonIn']['persona']
type Role = Schemas['PersonIn']['role']

type Job = { value: Persona; label: string; role: Role }

const DEFAULT_JOB: Job = { value: 'underwriter', label: 'Underwriter, Commercial Fire', role: 'staff' }

const JOBS: Job[] = [
  DEFAULT_JOB,
  { value: 'pricing_analyst', label: 'Pricing Analyst', role: 'staff' },
  { value: 'risk_surveyor', label: 'Risk Surveyor', role: 'staff' },
  { value: 'pricing_actuary', label: 'Pricing Actuary', role: 'owner' },
  { value: 'head_of_underwriting', label: 'Head of Underwriting', role: 'owner' },
  { value: 'chief_actuary', label: 'Chief Actuary', role: 'owner' },
  { value: 'platform_admin', label: 'Platform Admin', role: 'admin' },
]

const ROLES: { value: Role; label: string }[] = [
  { value: 'staff', label: 'Staff: reports rule costs, views rules' },
  { value: 'owner', label: 'Owner: renews, lightens or lets rules lapse' },
  { value: 'admin', label: 'Admin: everything, incl. users & settings' },
]

const EMPTY_PERSON: Schemas['PersonIn'] = {
  name: '',
  email: '',
  title: DEFAULT_JOB.label,
  persona: DEFAULT_JOB.value,
  role: DEFAULT_JOB.role,
}

function PersonaOptions({ personas }: { personas: Schemas['PersonaOut'][] }) {
  const option = (p: Schemas['PersonaOut']) => (
    <option key={p.id} value={p.id}>
      {p.name} · {p.title} ({p.role})
    </option>
  )
  const team = personas.filter((p) => !p.is_seed)
  const demo = personas.filter((p) => p.is_seed)
  return (
    <>
      {team.length > 0 && <optgroup label="Your team">{team.map(option)}</optgroup>}
      {demo.length > 0 && <optgroup label="Demo personas">{demo.map(option)}</optgroup>}
    </>
  )
}

export function Component() {
  const qc = useQueryClient()
  const { data, isError, error } = useQuery({
    queryKey: KEY,
    queryFn: ({ signal }) => api.get('/api/admin/users', { signal }),
  })
  const [email, setEmail] = useState('')
  const [person, setPerson] = useState('')
  const [draft, setDraft] = useState(EMPTY_PERSON)
  const save = useMutation({
    mutationFn: (body: Schemas['IdentityIn']) => api.put('/api/admin/users', { body }),
    onSuccess: (r, v) => {
      qc.setQueryData(KEY, r)
      toast.success(`${v.email} now signs in as ${r.personas.find((p) => p.id === v.user_id)?.name ?? v.user_id}.`)
    },
  })
  const create = useMutation({
    mutationFn: (body: Schemas['PersonIn']) => api.post('/api/admin/people', { body }),
    onSuccess: (r, v) => {
      qc.setQueryData(KEY, r)
      setDraft(EMPTY_PERSON)
      toast.success(`${v.name} added as ${v.role}. ${v.email} signs in as them from their next page load.`)
    },
  })
  const pickJob = (value: string) => {
    const job = JOBS.find((j) => j.value === value) ?? DEFAULT_JOB
    const prevDefault = JOBS.find((j) => j.value === draft.persona)?.label
    setDraft((d) => ({
      ...d,
      persona: job.value,
      role: job.role,
      title: !d.title || d.title === prevDefault ? job.label : d.title,
    }))
  }
  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="Users & roles"
        description="Choose who each Microsoft account acts as. The person decides the role: staff, owner or admin."
      />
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
                        {i.email} ·{' '}
                        {i.last_login_at ? `last seen ${new Date(i.last_login_at).toLocaleString('en-IN')}` : 'not signed in yet'}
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
          <div className="grid gap-6">
            <Card>
              <CardHeader>
                <CardTitle>Create a person</CardTitle>
                <CardDescription>Adds a real person with their own role and links their Microsoft email to them.</CardDescription>
              </CardHeader>
              <CardContent>
                <form
                  className="grid gap-4"
                  onSubmit={(e) => {
                    e.preventDefault()
                    create.mutate(draft)
                  }}
                >
                  <Field label="Full name" htmlFor="p-name">
                    <Input
                      id="p-name"
                      required
                      minLength={2}
                      value={draft.name}
                      onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                    />
                  </Field>
                  <Field label="Microsoft email" htmlFor="p-email">
                    <Input
                      id="p-email"
                      type="email"
                      required
                      value={draft.email}
                      onChange={(e) => setDraft({ ...draft, email: e.target.value })}
                    />
                  </Field>
                  <Field label="Job" htmlFor="p-job">
                    <NativeSelect id="p-job" value={draft.persona} onChange={(e) => pickJob(e.target.value)}>
                      {JOBS.map((j) => (
                        <option key={j.value} value={j.value}>
                          {j.label}
                        </option>
                      ))}
                    </NativeSelect>
                  </Field>
                  <Field label="Title" htmlFor="p-title">
                    <Input
                      id="p-title"
                      required
                      minLength={2}
                      value={draft.title}
                      onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                    />
                  </Field>
                  <Field label="Role" htmlFor="p-role">
                    <NativeSelect id="p-role" value={draft.role} onChange={(e) => setDraft({ ...draft, role: e.target.value as Role })}>
                      {ROLES.map((r) => (
                        <option key={r.value} value={r.value}>
                          {r.label}
                        </option>
                      ))}
                    </NativeSelect>
                  </Field>
                  <Button type="submit" disabled={create.isPending}>
                    <UserPlusIcon /> Create person
                  </Button>
                </form>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Link an email to someone</CardTitle>
                <CardDescription>Set who an email acts as before they first sign in.</CardDescription>
              </CardHeader>
              <CardContent>
                <form
                  className="grid gap-4"
                  onSubmit={(e) => {
                    e.preventDefault()
                    save.mutate({ email, user_id: person || (data.personas[0]?.id ?? '') }, { onSuccess: () => setEmail('') })
                  }}
                >
                  <Field label="Microsoft email" htmlFor="new-email">
                    <Input id="new-email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
                  </Field>
                  <Field label="Acts as" htmlFor="new-person">
                    <NativeSelect id="new-person" value={person || data.personas[0]?.id} onChange={(e) => setPerson(e.target.value)}>
                      <PersonaOptions personas={data.personas} />
                    </NativeSelect>
                  </Field>
                  <Button type="submit" variant="outline" disabled={save.isPending}>
                    <PlusIcon /> Link email
                  </Button>
                </form>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </>
  )
}
