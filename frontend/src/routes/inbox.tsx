import { BellIcon, CheckCheckIcon, InboxIcon, ShieldAlertIcon, UserXIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { EmailPreviewDialog, NotificationRow } from '@/components/notifications'
import { CountdownChip, OwnerChip, RuleId, StatusPill, TierBadge } from '@/components/rules/badges'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { RuleSummary } from '@/lib/api'
import { useInbox, useMarkAllRead, useMarkRead } from '@/lib/hooks'
import { useToday } from '@/lib/me'

function RuleList({ rules, today, pending = [] }: { rules: RuleSummary[]; today: string; pending?: string[] }) {
  return (
    <ul className="grid gap-2">
      {rules.map((r) => (
        <li key={r.id}>
          <Link
            to={`/rules/${r.id}`}
            className="flex flex-col gap-2 rounded-xl border border-border bg-surface p-4 transition-colors hover:bg-surface-2/60 sm:flex-row sm:items-center"
          >
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <RuleId id={r.id} />
                <span className="truncate font-medium">{r.title}</span>
              </div>
              <div className="mt-1.5 flex flex-wrap items-center gap-2">
                <StatusPill status={r.display_status} />
                <CountdownChip today={today} expiry={r.expiry_date} status={r.display_status} />
                <TierBadge tier={r.tier} />
                {pending.includes(r.id) && <span className="text-xs text-muted">Justification saved, decision pending</span>}
              </div>
            </div>
            <OwnerChip person={r.owner} />
          </Link>
        </li>
      ))}
    </ul>
  )
}

export function Component() {
  const { data, isPending, isError, refetch } = useInbox()
  const { data: today } = useToday()
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const [emailId, setEmailId] = useState<string | null>(null)

  if (isError)
    return <EmptyState icon={InboxIcon} title="Inbox didn't load" action={<Button onClick={() => void refetch()}>Try again</Button>} />
  if (isPending || !today)
    return (
      <div className="grid gap-4">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-96 rounded-xl" />
      </div>
    )

  const unread = data.notifications.unread
  const manage = data.can_manage_orphans
  return (
    <>
      <PageHeader
        eyebrow="Inbox"
        title="What needs you"
        description="Rules you must stand behind before they lapse, plus reminders and events. Reminders go out 14, 7 and 1 day(s) before expiry."
      />
      <Tabs defaultValue={data.my_rules.length > 0 || !manage ? 'mine' : 'manage'}>
        <TabsList>
          <TabsTrigger value="mine">
            <InboxIcon /> My rules <span className="num text-muted">{data.my_rules.length}</span>
          </TabsTrigger>
          {manage && (
            <TabsTrigger value="manage">
              <ShieldAlertIcon /> Orphans &amp; escalations{' '}
              <span className="num text-muted">{data.orphans.length + data.escalations.length}</span>
            </TabsTrigger>
          )}
          <TabsTrigger value="notifications">
            <BellIcon /> Notifications {unread > 0 && <span className="num rounded-full bg-brand px-1.5 text-[11px] text-brand-ink">{unread}</span>}
          </TabsTrigger>
        </TabsList>

        <TabsContent value="mine">
          {data.my_rules.length === 0 ? (
            <EmptyState
              icon={InboxIcon}
              title="Nothing needs you right now"
              description="Rules you own show up here when they are 30 days or less from expiry, or have a pending decision."
              action={
                <Button asChild variant="secondary">
                  <Link to="/rules">Browse rules</Link>
                </Button>
              }
            />
          ) : (
            <RuleList rules={data.my_rules} today={today.today} pending={data.pending_reviews} />
          )}
        </TabsContent>

        {manage && (
          <TabsContent value="manage" className="grid gap-6">
            <section>
              <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold">
                <UserXIcon aria-hidden className="size-4 text-status-orphan" /> Orphaned rules
              </h2>
              {data.orphans.length === 0 ? (
                <p className="text-sm text-muted">No orphans. Every rule in force has an owner who still works here.</p>
              ) : (
                <RuleList rules={data.orphans} today={today.today} />
              )}
            </section>
            <section>
              <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold">
                <ShieldAlertIcon aria-hidden className="size-4 text-status-escalated" /> Escalations
              </h2>
              {data.escalations.length === 0 ? (
                <p className="text-sm text-muted">No escalations. Critical rules escalate here instead of lapsing.</p>
              ) : (
                <RuleList rules={data.escalations} today={today.today} />
              )}
            </section>
          </TabsContent>
        )}

        <TabsContent value="notifications">
          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <div>
                <CardTitle>Notifications</CardTitle>
                <CardDescription>{unread} unread · generated from the simulated date</CardDescription>
              </div>
              <Button variant="ghost" size="sm" disabled={unread === 0 || markAll.isPending} onClick={() => markAll.mutate()}>
                <CheckCheckIcon /> Mark all read
              </Button>
            </CardHeader>
            <CardContent>
              {data.notifications.items.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted">No notifications yet.</p>
              ) : (
                <ul className="grid gap-1" data-testid="inbox-notifications">
                  {data.notifications.items.map((n) => (
                    <li key={n.id}>
                      <NotificationRow
                        n={n}
                        onOpen={() => !n.is_read && markRead.mutate(n.id)}
                        onEmail={() => {
                          setEmailId(n.id)
                          if (!n.is_read) markRead.mutate(n.id)
                        }}
                      />
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
      <EmailPreviewDialog id={emailId} onOpenChange={(o) => !o && setEmailId(null)} />
    </>
  )
}
