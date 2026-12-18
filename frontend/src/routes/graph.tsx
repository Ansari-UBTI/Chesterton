import { useQuery } from '@tanstack/react-query'
import { NetworkIcon } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { DocumentChip } from '@/components/ai/shared'
import { type GraphNode, KnowledgeGraph, NODE_TYPES } from '@/components/graph/knowledge-graph'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'

export function Component() {
  const { data, isError, error } = useQuery({
    queryKey: ['graph', 'all'],
    queryFn: ({ signal }) => api.get('/api/graph', { signal }),
  })
  const [types, setTypes] = useState(['rule', 'person', 'document', 'claim', 'glm_factor'])
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<GraphNode | null>(null)

  const shown = useMemo(() => {
    if (!data) return null
    const q = search.trim().toLowerCase()
    const typed = new Set(data.nodes.filter((n) => types.includes(n.type)).map((n) => n.id))
    let keep = typed
    if (q) {
      const hits = new Set(data.nodes.filter((n) => typed.has(n.id) && `${n.label} ${n.sub}`.toLowerCase().includes(q)).map((n) => n.id))
      keep = new Set(hits)
      for (const e of data.edges) {
        if (hits.has(e.source) && typed.has(e.target)) keep.add(e.target)
        if (hits.has(e.target) && typed.has(e.source)) keep.add(e.source)
      }
    }
    return {
      nodes: data.nodes.filter((n) => keep.has(n.id)),
      edges: data.edges.filter((e) => keep.has(e.source) && keep.has(e.target)),
    }
  }, [data, types, search])

  const label = (id: string) => data?.nodes.find((n) => n.id === id)?.label ?? id
  const links = selected ? (data?.edges.filter((e) => e.source === selected.id || e.target === selected.id) ?? []) : []

  return (
    <>
      <PageHeader
        eyebrow="Knowledge graph"
        title="How every rule connects"
        description="Rules, the people behind them, the memos and claims that started them, and the model factors they overlap."
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Input
          aria-label="Search the graph"
          placeholder="Search, e.g. flood or Vikram"
          className="w-full sm:w-64"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        {Object.entries(NODE_TYPES).map(([k, t]) => (
          <Button
            key={k}
            size="sm"
            variant={types.includes(k) ? 'default' : 'secondary'}
            aria-pressed={types.includes(k)}
            onClick={() => setTypes((v) => (v.includes(k) ? v.filter((x) => x !== k) : [...v, k]))}
          >
            <t.icon /> {t.label}
          </Button>
        ))}
      </div>
      {isError && <EmptyState icon={NetworkIcon} title="The graph could not be loaded" description={error.message} />}
      {!shown && !isError && <Skeleton className="h-[640px] rounded-xl" />}
      {shown &&
        (shown.nodes.length > 0 ? (
          <KnowledgeGraph data={shown} onSelect={setSelected} className="h-[calc(100dvh-320px)] min-h-[480px]" />
        ) : (
          <EmptyState icon={NetworkIcon} title="Nothing matches" description="Try another word, or switch more types on." />
        ))}
      <Sheet open={selected !== null} onOpenChange={(o) => !o && setSelected(null)}>
        <SheetContent>
          <SheetHeader>
            <SheetTitle>{selected?.label}</SheetTitle>
            <SheetDescription>{selected?.sub || NODE_TYPES[selected?.type ?? '']?.label}</SheetDescription>
          </SheetHeader>
          {selected && (
            <div className="grid content-start gap-5 overflow-y-auto p-5 text-sm">
              {typeof selected.data.rule_id === 'string' && (
                <Button asChild className="w-fit">
                  <Link to={`/rules/${selected.data.rule_id}`}>Open {selected.data.rule_id}</Link>
                </Button>
              )}
              {typeof selected.data.doc_id === 'string' && (
                <p>
                  Read the memo: <DocumentChip id={selected.data.doc_id} />
                </p>
              )}
              <section>
                <h3 className="mb-2 font-semibold">Connections</h3>
                <ul className="grid gap-1.5">
                  {links.map((e) => (
                    <li key={e.id}>
                      {label(e.source)} <span className="text-muted">{e.label.replace(/_/g, ' ').toLowerCase()}</span> {label(e.target)}
                    </li>
                  ))}
                </ul>
              </section>
            </div>
          )}
        </SheetContent>
      </Sheet>
    </>
  )
}
