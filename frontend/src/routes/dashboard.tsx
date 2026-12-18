import { CheckCircle2Icon, CircleDashedIcon, SparklesIcon } from 'lucide-react'
import { PageHeader } from '@/components/layout/page'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDate } from '@/lib/format'
import { useMe, useToday } from '@/lib/me'

function greeting(): string {
  const h = new Date().getHours() // wall clock is fine for a greeting; business dates use simulated_today
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

const CAPABILITY_COPY = {
  decide_own_rules: 'Justify, renew, lighten or let lapse your own rules',
  import_rules: 'Import rules from old memos with Rule Finder',
  manage_orphans_and_escalations: 'Reassign orphaned rules and decide escalations',
  admin: 'Usage & metrics, users, settings, Time Machine',
} as const

export function Component() {
  const { data: me } = useMe()
  const { data: today } = useToday()
  if (!me) return null

  return (
    <>
      <PageHeader
        eyebrow={today ? `Today in Chesterton · ${formatDate(today.today)}` : <Skeleton className="h-3 w-48" />}
        title={
          <>
            {greeting()}, <span className="text-sunset">{me.user.name.split(' ')[0]}</span>
          </>
        }
        description="Every rule must prove it is still needed. The dashboard with expiring, lapsed and orphaned rules arrives in Phase 3."
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {['Active rules', 'Expiring ≤ 30 days', 'Orphaned', 'Hours saved'].map((label) => (
          <Card key={label} className="p-5">
            <p className="text-sm text-muted">{label}</p>
            <Skeleton className="mt-3 h-8 w-20" />
            <Skeleton className="mt-3 h-3 w-28" />
          </Card>
        ))}
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Your access</CardTitle>
            <CardDescription>
              Signed in as {me.user.title} ({me.user.role}). The server checks these on every request.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-2.5 sm:grid-cols-2">
              <li className="flex items-start gap-2 text-sm">
                <CheckCircle2Icon aria-hidden className="mt-0.5 size-4 text-status-active" />
                View rules, report costs, price tenants, ask Chesterton
              </li>
              {(Object.keys(CAPABILITY_COPY) as (keyof typeof CAPABILITY_COPY)[]).map((k) => {
                const ok = me.capabilities[k]
                return (
                  <li key={k} className={`flex items-start gap-2 text-sm ${ok ? '' : 'text-muted'}`}>
                    {ok ? (
                      <CheckCircle2Icon aria-hidden className="mt-0.5 size-4 text-status-active" />
                    ) : (
                      <CircleDashedIcon aria-hidden className="mt-0.5 size-4" />
                    )}
                    <span>
                      {CAPABILITY_COPY[k]}
                      <span className="sr-only">{ok ? ' (allowed)' : ' (not available)'}</span>
                    </span>
                  </li>
                )
              })}
            </ul>
          </CardContent>
        </Card>
        <Card className="relative overflow-hidden">
          <div aria-hidden className="absolute inset-x-0 top-0 h-1 bg-sunset" />
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <SparklesIcon aria-hidden className="size-4 text-sunset-2" /> AI advises, humans decide
            </CardTitle>
            <CardDescription>
              Chesterton's AI finds rules in old memos, explains why they exist and grades justifications. Every
              status change is a human decision.
            </CardDescription>
          </CardHeader>
        </Card>
      </div>
    </>
  )
}
