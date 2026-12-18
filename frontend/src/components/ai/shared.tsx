import { useQuery } from '@tanstack/react-query'
import { SparklesIcon } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { formatDate } from '@/lib/format'

export function AiCaption() {
  return (
    <p className="flex items-center gap-1.5 text-xs text-muted">
      <SparklesIcon aria-hidden className="size-3 text-sunset-2" /> AI-generated, verify before acting
    </p>
  )
}

export function AiPanel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-2.5 rounded-xl border border-brand/20 bg-brand-soft/40 p-4">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        <SparklesIcon aria-hidden className="size-4 shrink-0 text-sunset-2" /> {title}
      </h3>
      {children}
    </section>
  )
}

/** Citation chip for a document: opens the source memo. */
export function DocumentChip({ id, label }: { id: string; label?: string }) {
  const [open, setOpen] = useState(false)
  const doc = useQuery({
    queryKey: ['documents', id],
    queryFn: ({ signal }) => api.get('/api/documents/{doc_id}', { params: { doc_id: id }, signal }),
    enabled: open,
    staleTime: Infinity,
  })
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} title={label ?? `Open ${id}`} className="chip-cite">
        {id}
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[80dvh] max-w-2xl overflow-y-auto">
          <DialogTitle className="pr-8">{doc.data?.title ?? id}</DialogTitle>
          <DialogDescription>
            {doc.data ? `${doc.data.author_name ?? 'Unknown author'} · ${formatDate(doc.data.doc_date)}` : 'Source document'}
          </DialogDescription>
          {doc.data ? (
            <p className="whitespace-pre-wrap text-sm leading-relaxed">{doc.data.body}</p>
          ) : doc.isError ? (
            <p className="text-sm text-muted">This document could not be loaded.</p>
          ) : (
            <Skeleton className="h-48" />
          )}
        </DialogContent>
      </Dialog>
    </>
  )
}
