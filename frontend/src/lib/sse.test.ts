import { expect, it } from 'vitest'
import { parseSSE, type SSEEvent } from './sse'

it('reassembles events split across network chunks, including multi-byte characters', async () => {
  const bytes = new TextEncoder().encode(
    'event: delta\ndata: {"text":"₹3.2 crore"}\n\nevent: done\ndata: {"citations":[]}\n\n',
  )
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      for (let i = 0; i < bytes.length; i += 7) c.enqueue(bytes.slice(i, i + 7))
      c.close()
    },
  })
  const events: SSEEvent[] = []
  for await (const e of parseSSE(body)) events.push(e)
  expect(events).toEqual([
    { event: 'delta', data: { text: '₹3.2 crore' } },
    { event: 'done', data: { citations: [] } },
  ])
})
