import { MailIcon } from 'lucide-react'
import { Link } from 'react-router'
import { LogoMark } from '@/components/brand/logo'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import type { NotificationItem } from '@/lib/api'
import { formatDate } from '@/lib/format'
import { useEmailPreview } from '@/lib/hooks'
import { cn } from '@/lib/utils'
import { kindMeta } from './notifications-meta'

export function NotificationRow({
  n,
  onOpen,
  onEmail,
  compact = false,
}: {
  n: NotificationItem
  onOpen?: () => void
  onEmail?: () => void
  compact?: boolean
}) {
  const meta = kindMeta(n.kind)
  return (
    <div className={cn('flex items-start gap-3 rounded-lg p-3', !n.is_read && 'bg-brand-soft/50')} data-testid={`notification-${n.kind}`}>
      <span
        className="flex size-8 shrink-0 items-center justify-center rounded-full"
        style={{ color: meta.color, background: `color-mix(in oklab, ${meta.color} 14%, transparent)` }}
      >
        <meta.icon aria-hidden className="size-4" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted">
          <span className="font-medium" style={{ color: `color-mix(in oklab, ${meta.color} 75%, var(--ink))` }}>
            {meta.label}
          </span>
          <span className="num">{formatDate(n.created_on)}</span>
          {!n.is_read && <span className="rounded-full bg-brand px-1.5 text-[10px] font-semibold text-brand-ink">New</span>}
        </p>
        <p className={cn('mt-0.5 text-sm', compact && 'line-clamp-2')}>{n.message}</p>
        <div className="mt-1.5 flex flex-wrap gap-3 text-xs">
          {n.rule_id && (
            <Link to={`/rules/${n.rule_id}`} onClick={onOpen} className="font-medium text-brand hover:underline">
              Open {n.rule_id}
            </Link>
          )}
          {onEmail && (
            <button type="button" onClick={onEmail} className="inline-flex items-center gap-1 text-muted hover:text-ink">
              <MailIcon className="size-3.5" aria-hidden /> Email preview
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

/** The reminder as a formatted email. Simulated: Chesterton never sends email. */
export function EmailPreviewDialog({ id, onOpenChange }: { id: string | null; onOpenChange: (open: boolean) => void }) {
  const { data: email, isPending } = useEmailPreview(id)
  return (
    <Dialog open={id !== null} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl p-0" data-testid="email-preview">
        <div className="border-b border-border px-6 pb-4 pt-6">
          <DialogTitle className="flex items-center gap-2">
            <MailIcon aria-hidden className="size-4 text-brand" /> Email preview
          </DialogTitle>
          <DialogDescription>Simulated. Chesterton shows what would be sent; it never sends email.</DialogDescription>
        </div>
        {isPending || !email ? (
          <div className="grid gap-2 p-6">
            <Skeleton className="h-4 w-1/2" />
            <Skeleton className="h-40" />
          </div>
        ) : (
          <div className="px-6 pb-6">
            <dl className="grid grid-cols-[64px_1fr] gap-y-1 py-3 text-sm">
              <dt className="text-muted">From</dt>
              <dd>Chesterton &lt;no-reply@chesterton.demo&gt;</dd>
              <dt className="text-muted">To</dt>
              <dd>
                {email.to_name} &lt;{email.to_email}&gt;
              </dd>
              <dt className="text-muted">Date</dt>
              <dd className="num">{formatDate(email.sent_on)}</dd>
              <dt className="text-muted">Subject</dt>
              <dd className="font-semibold">{email.subject}</dd>
            </dl>
            <div className="overflow-hidden rounded-xl border border-border bg-background">
              <div className="flex items-center gap-2 bg-[#0b0d17] px-5 py-3 text-white">
                <LogoMark className="size-6" />
                <span className="font-semibold tracking-tight">Chesterton</span>
                <span className="ml-auto text-xs text-white/60">Shield General Insurance</span>
              </div>
              <div className="h-1 bg-sunset" aria-hidden />
              <div className="grid gap-3 bg-surface px-6 py-5 text-sm leading-relaxed">
                <p className="text-base font-semibold">{email.heading}</p>
                {email.body.map((p, i) => (
                  <p key={i} className={cn(i === email.body.length - 1 && 'italic text-muted')}>
                    {p}
                  </p>
                ))}
                <div>
                  <Button asChild size="sm">
                    <Link to={email.cta_path} onClick={() => onOpenChange(false)}>
                      {email.cta_label}
                    </Link>
                  </Button>
                </div>
              </div>
              <p className="border-t border-border bg-surface-2/60 px-6 py-3 text-xs text-muted">{email.footer}</p>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
