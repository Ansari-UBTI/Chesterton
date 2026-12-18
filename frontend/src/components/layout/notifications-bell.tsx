import { BellIcon, CheckCheckIcon } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { EmailPreviewDialog, NotificationRow } from '@/components/notifications'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { useMarkAllRead, useMarkRead, useNotifications } from '@/lib/hooks'

export function NotificationsBell() {
  const { data } = useNotifications()
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const [open, setOpen] = useState(false)
  const [emailId, setEmailId] = useState<string | null>(null)
  const unread = data?.unread ?? 0
  const items = data?.items.slice(0, 6) ?? []

  return (
    <>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            variant="ghost"
            size="icon-sm"
            className="relative"
            aria-label={unread > 0 ? `Notifications, ${unread} unread` : 'Notifications'}
            data-testid="notifications-bell"
          >
            <BellIcon />
            {unread > 0 && (
              <span
                className="num absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-sunset px-1 text-[10px] font-semibold text-white ring-2 ring-surface"
                data-testid="unread-count"
              >
                {unread > 99 ? '99+' : unread}
              </span>
            )}
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-[380px] p-0">
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <p className="font-semibold">Notifications</p>
            <Button variant="ghost" size="sm" disabled={unread === 0 || markAll.isPending} onClick={() => markAll.mutate()}>
              <CheckCheckIcon /> Mark all read
            </Button>
          </div>
          <div className="max-h-[420px] overflow-y-auto p-1.5">
            {items.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-muted">You're all caught up.</p>
            ) : (
              items.map((n) => (
                <NotificationRow
                  key={n.id}
                  n={n}
                  compact
                  onOpen={() => {
                    setOpen(false)
                    if (!n.is_read) markRead.mutate(n.id)
                  }}
                  onEmail={() => {
                    setOpen(false)
                    setEmailId(n.id)
                    if (!n.is_read) markRead.mutate(n.id)
                  }}
                />
              ))
            )}
          </div>
          <div className="border-t border-border p-2">
            <Button asChild variant="ghost" size="sm" className="w-full">
              <Link to="/inbox" onClick={() => setOpen(false)}>
                Open inbox
              </Link>
            </Button>
          </div>
        </PopoverContent>
      </Popover>
      <EmailPreviewDialog id={emailId} onOpenChange={(o) => !o && setEmailId(null)} />
    </>
  )
}
