import { useQuery } from '@tanstack/react-query'
import { Loader2Icon, PlusIcon, SendIcon, SparklesIcon } from 'lucide-react'
import { Fragment, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/input'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { api, ApiError, apiFetch, type Schemas } from '@/lib/api'
import { parseSSE } from '@/lib/sse'
import { cn } from '@/lib/utils'
import { DocumentChip } from './shared'

type Citation = Schemas['CitationOut']
interface Message {
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  error?: boolean
}

function Cite({ id, label, onNavigate }: { id: string; label?: string; onNavigate: () => void }) {
  if (/^D\d+$/.test(id)) return <DocumentChip id={id} {...(label ? { label } : {})} />
  if (/^R\d+$/.test(id))
    return (
      <Link to={`/rules/${id}`} onClick={onNavigate} title={label ?? `Open ${id}`} className="chip-cite">
        {id}
      </Link>
    )
  return (
    <span className="chip-cite" title={label}>
      {id}
    </span>
  )
}

const CITE_ID = /^(?:D\d{2,}|R\d{2,}|CLM-\d{4})$/

/** Renders **bold** and turns [D15] / [R01, D01] into chips. */
function RichText({ text, onNavigate }: { text: string; onNavigate: () => void }) {
  return (
    <>
      {text.split(/(\*\*[^*]+\*\*|\[[^\]\n]{2,60}\])/g).map((part, i) => {
        if (part.length > 4 && part.startsWith('**') && part.endsWith('**'))
          return <strong key={i}>{part.slice(2, -2)}</strong>
        if (part.startsWith('[') && part.endsWith(']')) {
          const ids = part.slice(1, -1).split(/[,;\s]+/)
          if (ids.every((x) => CITE_ID.test(x))) return ids.map((x) => <Cite key={`${i}-${x}`} id={x} onNavigate={onNavigate} />)
        }
        return <Fragment key={i}>{part}</Fragment>
      })}
    </>
  )
}

const TOOL_COPY: Record<string, string> = {
  get_rule: 'Looking up the rule…',
  get_scorecard: 'Reading the scorecard…',
  search_rules: 'Searching the register…',
  price_tenant: 'Pricing the tenant…',
}

/** Floating launcher on every page + the Ask Chesterton drawer (streaming answers with citations). */
export function ChatLauncher() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState<Message[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const abort = useRef<AbortController | null>(null)
  const end = useRef<HTMLDivElement>(null)
  const suggestions = useQuery({
    queryKey: ['chat', 'suggestions'],
    queryFn: ({ signal }) => api.get('/api/chat/suggestions', { signal }),
    enabled: open,
    staleTime: Infinity,
  })

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end' })
  }, [messages, status])
  useEffect(() => () => abort.current?.abort(), [])

  const patchLast = (fn: (m: Message) => Message) =>
    setMessages((all) => all.map((m, i) => (i === all.length - 1 ? fn(m) : m)))

  const send = async (text: string) => {
    const message = text.trim()
    if (!message || busy) return
    setInput('')
    setBusy(true)
    setStatus('Finding sources…')
    setMessages((m) => [...m, { role: 'user', content: message }, { role: 'assistant', content: '' }])
    const controller = new AbortController()
    abort.current = controller
    const current = () => abort.current === controller
    try {
      const res = await apiFetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({ message, session_id: sessionId }),
        signal: controller.signal,
      })
      if (!res.body) throw new Error('No answer received.')
      for await (const { event, data } of parseSSE(res.body)) {
        if (!current()) return
        if (event === 'session') setSessionId(data.session_id as string)
        else if (event === 'tool') setStatus(TOOL_COPY[data.name as string] ?? 'Checking the records…')
        else if (event === 'delta') {
          setStatus('')
          patchLast((m) => ({ ...m, content: m.content + (data.text as string) }))
        } else if (event === 'done') patchLast((m) => ({ ...m, citations: data.citations as Citation[] }))
        else if (event === 'error') patchLast((m) => ({ ...m, error: true, content: m.content || (data.detail as string) }))
      }
    } catch (err) {
      if (!current()) return
      const detail = err instanceof ApiError ? err.detail : 'The answer was interrupted. Please try again.'
      patchLast((m) => ({ ...m, error: true, content: m.content || detail }))
    } finally {
      if (current()) {
        abort.current = null
        setBusy(false)
        setStatus('')
      }
    }
  }

  const reset = () => {
    const running = abort.current
    abort.current = null
    running?.abort()
    setBusy(false)
    setStatus('')
    setMessages([])
    setSessionId(null)
  }
  const close = () => setOpen(false)

  return (
    <>
      <button
        type="button"
        aria-label="Ask Chesterton"
        onClick={() => setOpen(true)}
        className="fixed bottom-5 right-5 z-40 flex size-13 items-center justify-center rounded-full bg-sunset text-white shadow-soft transition-transform hover:scale-105"
      >
        <SparklesIcon className="size-6" />
      </button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent className="max-w-[420px]">
          <SheetHeader>
            <SheetTitle className="flex items-center gap-2">
              <SparklesIcon aria-hidden className="size-4 text-sunset-2" /> Ask Chesterton
            </SheetTitle>
            <SheetDescription>Answers cite the memos and rules they come from.</SheetDescription>
          </SheetHeader>
          <div className="flex-1 overflow-y-auto p-5" data-testid="chat-log">
            {messages.length === 0 ? (
              <div className="grid gap-2">
                <p className="mb-1 text-sm text-muted">Try one of these:</p>
                {suggestions.data?.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => void send(q)}
                    className="rounded-lg border border-border p-3 text-left text-sm hover:border-brand/40 hover:bg-surface-2"
                  >
                    {q}
                  </button>
                ))}
              </div>
            ) : (
              <ul className="grid gap-4">
                {messages.map((m, i) =>
                  m.role === 'assistant' && !m.content ? null : (
                    <li
                      key={i}
                      className={cn(
                        'whitespace-pre-wrap text-sm leading-relaxed',
                        m.role === 'user' && 'ml-8 justify-self-end rounded-xl bg-brand px-3.5 py-2.5 text-brand-ink',
                        m.error && 'rounded-lg border border-status-overdue/40 bg-status-overdue/10 p-3',
                      )}
                    >
                      {m.role === 'user' ? m.content : <RichText text={m.content} onNavigate={close} />}
                      {m.citations && m.citations.length > 0 && (
                        <div className="mt-3 flex flex-wrap items-center gap-1 border-t border-border pt-2 text-xs text-muted">
                          Sources:
                          {m.citations.map((c) => (
                            <Cite key={c.id} id={c.id} label={c.label} onNavigate={close} />
                          ))}
                        </div>
                      )}
                    </li>
                  ),
                )}
                {status && (
                  <li role="status" className="flex items-center gap-2 text-sm text-muted">
                    <Loader2Icon aria-hidden className="size-4 animate-spin" /> {status}
                  </li>
                )}
              </ul>
            )}
            <div ref={end} />
          </div>
          <form
            className="grid gap-2 border-t border-border p-4"
            onSubmit={(e) => {
              e.preventDefault()
              void send(input)
            }}
          >
            <Textarea
              aria-label="Your question"
              rows={2}
              className="min-h-16"
              maxLength={4000}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  void send(input)
                }
              }}
              placeholder="Why did R01 exist and what changed?"
            />
            <div className="flex items-center justify-between">
              <Button type="button" variant="ghost" size="sm" disabled={messages.length === 0} onClick={reset}>
                <PlusIcon /> New chat
              </Button>
              <Button type="submit" size="sm" disabled={!input.trim() || busy}>
                <SendIcon /> Ask
              </Button>
            </div>
            <p className="text-xs text-muted">AI advises, humans decide. Demo data only.</p>
          </form>
        </SheetContent>
      </Sheet>
    </>
  )
}
