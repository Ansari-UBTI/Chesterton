import { CalendarDaysIcon, HistoryIcon, Loader2Icon, RotateCcwIcon, SunsetIcon } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import type { TimeMachineResult } from '@/lib/api'
import { addMonthsISO, formatDate } from '@/lib/format'
import { useResetDemo, useTimeMachine } from '@/lib/hooks'
import { useMe, useToday } from '@/lib/me'

function addDaysISO(iso: string, days: number): string {
  const [y, m, d] = iso.split('-').map(Number) as [number, number, number]
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10)
}

function SunsetToast({ title, body }: { title: string; body?: string }) {
  return (
    <div className="relative w-[356px] overflow-hidden rounded-xl border border-border bg-surface p-4 shadow-soft">
      <div aria-hidden className="absolute inset-y-0 left-0 w-1.5 bg-sunset" />
      <div aria-hidden className="lapse-sweep absolute inset-0 opacity-15" />
      <div className="relative flex gap-3 pl-1">
        <SunsetIcon aria-hidden className="mt-0.5 size-5 shrink-0 text-sunset-2" />
        <div>
          <p className="text-sm font-semibold text-ink">{title}</p>
          {body && <p className="mt-0.5 text-xs text-muted">{body}</p>}
        </div>
      </div>
    </div>
  )
}

function announce(result: TimeMachineResult) {
  if (result.changes.length === 0) {
    toast.success(`Now ${formatDate(result.to_date)}. No rules changed.`, {
      description: `${result.notifications_sent} notification${result.notifications_sent === 1 ? '' : 's'} sent.`,
    })
    return
  }
  result.changes.forEach((c, i) => {
    setTimeout(() => {
      toast.custom(() => <SunsetToast title={c.message} body={c.title} />, { duration: 7000 })
    }, i * 450)
  })
}

/** "Today in Chesterton" pill. Admins get the Time Machine: +7 / +14 / +30 / pick a date / Reset demo. */
export function SimulatedDatePill() {
  const { data, isLoading } = useToday()
  const { data: me } = useMe()
  const travel = useTimeMachine()
  const reset = useResetDemo()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [pick, setPick] = useState('')
  const [confirmReset, setConfirmReset] = useState(false)
  if (isLoading || !data) return <Skeleton className="h-8 w-44 rounded-full" />

  const pill = (
    <span className="inline-flex h-8 shrink-0 items-center gap-2 whitespace-nowrap rounded-full border border-border bg-surface px-3 text-[13px] shadow-sm">
      <CalendarDaysIcon aria-hidden className="size-4 text-sunset-2" />
      <span className="hidden text-muted xl:inline">Today in Chesterton:</span>
      <span className="num font-medium" data-testid="simulated-today">
        {formatDate(data.today)}
      </span>
    </span>
  )

  if (!me?.capabilities.admin || !data.demo_mode)
    return (
      <Tooltip>
        <TooltipTrigger asChild>
          <span tabIndex={0}>{pill}</span>
        </TooltipTrigger>
        <TooltipContent>All expiries and KPIs are relative to this simulated date.</TooltipContent>
      </Tooltip>
    )

  const go = (body: { days?: number; to?: string }) =>
    travel.mutate(body, {
      onSuccess: (r) => {
        setOpen(false)
        announce(r)
        void navigate('/dashboard')
      },
    })
  const busy = travel.isPending || reset.isPending

  return (
    <Popover open={open} onOpenChange={(o) => (setOpen(o), setConfirmReset(false))}>
      <PopoverTrigger asChild>
        <button type="button" aria-label="Open Time Machine" className="rounded-full hover:opacity-90" data-testid="time-machine-trigger">
          {pill}
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-80">
        <div className="mb-3 flex items-center gap-2">
          <HistoryIcon aria-hidden className="size-4 text-brand" />
          <p className="font-semibold">Time Machine</p>
          {busy && <Loader2Icon aria-hidden className="ml-auto size-4 animate-spin text-muted" />}
        </div>
        <p className="mb-3 text-sm text-muted">
          Move Chesterton's date forward. The sweep runs: unjustified rules lapse, critical rules escalate, owners are
          notified.
        </p>
        <div className="grid grid-cols-3 gap-2">
          {[7, 14, 30].map((d) => (
            <Button key={d} variant="secondary" disabled={busy} onClick={() => go({ days: d })} data-testid={`time-plus-${d}`}>
              +{d} days
            </Button>
          ))}
        </div>
        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (pick) go({ to: pick })
          }}
        >
          <Input
            type="date"
            aria-label="Jump to date"
            min={addDaysISO(data.today, 1)}
            max={addMonthsISO(data.today, 24)}
            value={pick}
            onChange={(e) => setPick(e.target.value)}
          />
          <Button type="submit" variant="secondary" disabled={!pick || busy}>
            Go
          </Button>
        </form>
        <div className="mt-4 border-t border-border pt-3">
          {confirmReset ? (
            <div className="grid gap-2">
              <p className="text-sm">Restore every rule, review and notification to the seeded demo (18 Dec 2026)?</p>
              <div className="flex justify-end gap-2">
                <Button variant="ghost" size="sm" onClick={() => setConfirmReset(false)}>
                  Cancel
                </Button>
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={busy}
                  data-testid="reset-demo-confirm"
                  onClick={() =>
                    reset.mutate(undefined, {
                      onSuccess: (r) => {
                        setOpen(false)
                        toast.success(`Demo reset to ${formatDate(r.today)}.`)
                      },
                    })
                  }
                >
                  Reset demo
                </Button>
              </div>
            </div>
          ) : (
            <Button variant="ghost" size="sm" className="w-full justify-start text-muted" onClick={() => setConfirmReset(true)} data-testid="reset-demo">
              <RotateCcwIcon /> Reset demo
            </Button>
          )}
        </div>
      </PopoverContent>
    </Popover>
  )
}
