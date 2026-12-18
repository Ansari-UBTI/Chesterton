import { EyeIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useMe, useViewAs } from '@/lib/me'

/** Always-visible reminder that an admin is acting as a demo persona. */
export function PersonaBanner() {
  const { data: me } = useMe()
  const viewAs = useViewAs()
  if (!me?.viewing_as) return null
  return (
    <div
      role="status"
      className="flex items-center justify-center gap-3 bg-sunset px-4 py-1.5 text-[13px] font-medium text-white"
    >
      <EyeIcon aria-hidden className="size-4" />
      <span>
        Viewing as {me.user.name} ({me.user.title}). Actions are recorded as {me.user.name.split(' ')[0]}.
      </span>
      <Button
        size="sm"
        variant="ghost"
        className="h-6 rounded-md bg-white/15 px-2 text-white hover:bg-white/25 hover:text-white"
        onClick={() => viewAs.mutate(null)}
        disabled={viewAs.isPending}
      >
        Back to myself
      </Button>
    </div>
  )
}
