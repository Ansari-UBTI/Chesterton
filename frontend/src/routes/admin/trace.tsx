import { useQuery } from '@tanstack/react-query'
import { ActivityIcon } from 'lucide-react'
import { useParams } from 'react-router'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'

const KIND: Record<string, string> = {
  llm: 'var(--brand)',
  embedding: 'var(--status-orphan)',
  retrieval: 'var(--status-active)',
  graph: 'var(--status-expiring)',
  tool: 'var(--sunset-3)',
  db: 'var(--status-lapsed)',
}

export function Component() {
  const { id = '' } = useParams()
  const { data, isError, error } = useQuery({
    queryKey: ['admin', 'trace', id],
    queryFn: ({ signal }) => api.get('/api/admin/traces/{trace_id}', { params: { trace_id: id }, signal }),
  })
  if (isError) return <EmptyState icon={ActivityIcon} title="Trace not found" description={error.message} />
  if (!data) return <Skeleton className="h-96 rounded-xl" />
  const total = Math.max(1, data.duration_ms, ...data.spans.map((s) => s.offset_ms + s.duration_ms))
  return (
    <>
      <PageHeader
        eyebrow="Trace"
        title={data.name}
        description={`${new Date(data.started_at).toLocaleString('en-IN')} · ${(data.duration_ms / 1000).toFixed(1)} s · ${data.status}${data.user_name ? ` · ${data.user_name}` : ''}`}
      />
      <div className="grid gap-6">
        {data.error && <p className="rounded-lg border border-status-escalated/40 bg-status-escalated/10 p-3 text-sm">{data.error}</p>}
        <Card>
          <CardHeader>
            <CardTitle>What took the time</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2">
            {data.spans.map((s) => (
              <div key={s.id} className="grid grid-cols-[minmax(0,12rem)_1fr_4.5rem] items-center gap-3 text-sm">
                <span className="truncate" title={s.name}>
                  {s.name} <span className="text-xs text-muted">{s.kind}</span>
                </span>
                <span className="relative h-4 rounded bg-surface-2">
                  <span
                    className="absolute inset-y-0 min-w-0.5 rounded"
                    style={{
                      left: `${(s.offset_ms / total) * 100}%`,
                      width: `${(s.duration_ms / total) * 100}%`,
                      background: s.status === 'error' ? 'var(--status-escalated)' : (KIND[s.kind] ?? 'var(--muted)'),
                    }}
                  />
                </span>
                <span className="num text-right text-xs text-muted">{s.duration_ms} ms</span>
              </div>
            ))}
          </CardContent>
        </Card>
        {data.calls.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>AI calls</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="num divide-y divide-border text-sm">
                {data.calls.map((c, i) => (
                  <li key={i} className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2">
                    <span>
                      {c.feature.replace(/_/g, ' ')} <span className="text-muted">· {c.model}</span>
                    </span>
                    <span className="text-muted">
                      {c.input_tokens} in ({c.cached_tokens} cached) · {c.output_tokens} out ({c.reasoning_tokens} reasoning) ·{' '}
                      {c.cost_usd === null ? 'pricing not set' : `$${c.cost_usd.toFixed(5)}`} · {c.latency_ms} ms
                      {c.ttft_ms !== null && ` · first token ${c.ttft_ms} ms`}
                    </span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}
      </div>
    </>
  )
}
