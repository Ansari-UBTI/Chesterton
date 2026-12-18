import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Me } from './api'
import { useAuth } from './auth/session'
import { qk } from './query'

export function useMe() {
  const { signedIn } = useAuth()
  return useQuery({
    queryKey: qk.me,
    queryFn: ({ signal }) => api.get('/api/me', { signal }),
    enabled: signedIn,
    staleTime: 5 * 60_000,
  })
}

export function useToday() {
  const { signedIn } = useAuth()
  return useQuery({
    queryKey: qk.today,
    queryFn: ({ signal }) => api.get('/api/settings/today', { signal }),
    enabled: signedIn,
    staleTime: 60_000,
  })
}

export function useViewAs() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (personaId: string | null) => api.post('/api/session/view-as', { body: { persona_id: personaId } }),
    onSuccess: async (me: Me) => {
      qc.setQueryData(qk.me, me)
      // Everything the user sees depends on who they are: refetch all.
      await qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
    },
  })
}

export type Role = Me['user']['role']

export function hasRole(me: Me | undefined, ...roles: Role[]): boolean {
  if (!me) return false
  return me.user.role === 'admin' || roles.includes(me.user.role)
}
