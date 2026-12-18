import { useQuery } from '@tanstack/react-query'
import { NetworkIcon } from 'lucide-react'
import { useNavigate } from 'react-router'
import { EmptyState } from '@/components/layout/page'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { KnowledgeGraph } from './knowledge-graph'

/** One rule's neighbourhood: who owned it, which memo and claim started it, what changed since. */
export function FenceMap({ ruleId }: { ruleId: string }) {
  const navigate = useNavigate()
  const { data, isError, error } = useQuery({
    queryKey: ['graph', ruleId],
    queryFn: ({ signal }) => api.get('/api/graph', { query: { rule_id: ruleId }, signal }),
  })
  if (isError) return <EmptyState icon={NetworkIcon} title="The fence map could not be loaded" description={error.message} />
  if (!data) return <Skeleton className="h-[520px] rounded-xl" />
  return (
    <div className="grid gap-3">
      <KnowledgeGraph
        data={data}
        rootId={`rule:${ruleId}`}
        className="h-[520px]"
        onSelect={(n) => {
          if (n.type === 'rule' && n.data.rule_id !== ruleId) void navigate(`/rules/${n.data.rule_id as string}`)
        }}
      />
      <p className="text-xs text-muted">
        Red dashes: the owner has left. Amber dashes: the model already prices this risk. Green: something fixed the original problem.
      </p>
    </div>
  )
}
