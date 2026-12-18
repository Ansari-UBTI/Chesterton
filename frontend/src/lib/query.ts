import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { ApiError } from './api'

/** Query keys per resource. Mutations invalidate these instead of Next's revalidatePath. */
export const qk = {
  me: ['me'] as const,
  today: ['settings', 'today'] as const,
  rules: {
    all: ['rules'] as const,
    list: ['rules', 'list'] as const,
    detail: (id: string) => ['rules', 'detail', id] as const,
    history: (id: string) => ['rules', 'history', id] as const,
    costReports: (id: string) => ['rules', 'cost-reports', id] as const,
  },
  people: ['people'] as const,
  dashboard: ['dashboard'] as const,
  inbox: ['inbox'] as const,
  notifications: ['notifications'] as const,
  reports: {
    options: ['cost-reports', 'options'] as const,
    mine: ['cost-reports', 'mine'] as const,
  },
}

function describe(error: unknown): { title: string; description?: string } {
  if (error instanceof ApiError) return { title: error.title, description: error.detail }
  if (error instanceof Error) return { title: 'Something went wrong', description: error.message }
  return { title: 'Something went wrong' }
}

let onUnauthorized: (() => void) | null = null
export function setUnauthorizedHandler(fn: () => void): void {
  onUnauthorized = fn
}

function handleError(error: unknown, silent: boolean): void {
  if (error instanceof ApiError && error.status === 401) {
    onUnauthorized?.()
    return
  }
  if (silent) return
  const { title, description } = describe(error)
  toast.error(title, description ? { description } : undefined)
}

export const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error, query) => handleError(error, query.meta?.silent === true),
  }),
  mutationCache: new MutationCache({
    onError: (error, _v, _c, mutation) => handleError(error, mutation.meta?.silent === true),
  }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 5 * 60_000,
      refetchOnWindowFocus: false,
      retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
    },
  },
})

declare module '@tanstack/react-query' {
  interface Register {
    queryMeta: { silent?: boolean }
    mutationMeta: { silent?: boolean }
  }
}
