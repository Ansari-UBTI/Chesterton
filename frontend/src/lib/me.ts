import { useQuery } from '@tanstack/react-query'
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


export type Role = Me['user']['role']

export function hasRole(me: Me | undefined, ...roles: Role[]): boolean {
  if (!me) return false
  return me.user.role === 'admin' || roles.includes(me.user.role)
}
