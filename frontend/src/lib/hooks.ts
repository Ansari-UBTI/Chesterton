/** TanStack Query hooks for the Chesterton API. Mutations invalidate the affected keys (no revalidatePath). */
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { api, type DecisionInput, type Schemas, type TimeMachineResult } from './api'
import { useAuth } from './auth/session'
import { publishLapseMoment } from './lapse-moment'
import { qk } from './query'

function useSignedIn() {
  return useAuth().signedIn
}

/** Everything that depends on rule state or the simulated date. */
export async function invalidateRuleState(qc: QueryClient): Promise<void> {
  await Promise.all([
    qc.invalidateQueries({ queryKey: qk.rules.all }),
    qc.invalidateQueries({ queryKey: qk.dashboard }),
    qc.invalidateQueries({ queryKey: qk.inbox }),
    qc.invalidateQueries({ queryKey: qk.notifications }),
    qc.invalidateQueries({ queryKey: qk.reports.options }),
    qc.invalidateQueries({ queryKey: ['quotes'] }),
    qc.invalidateQueries({ queryKey: ['campus'] }),
    qc.invalidateQueries({ queryKey: ['graph'] }),
  ])
}

// ---------------------------------------------------------------- rules
export function useRules() {
  return useQuery({
    queryKey: qk.rules.list,
    queryFn: ({ signal }) => api.get('/api/rules', { signal }),
    enabled: useSignedIn(),
  })
}

export function useRule(id: string) {
  return useQuery({
    queryKey: qk.rules.detail(id),
    queryFn: ({ signal }) => api.get('/api/rules/{rule_id}', { params: { rule_id: id }, signal }),
    enabled: useSignedIn() && Boolean(id),
  })
}

export function useRuleHistory(id: string) {
  return useQuery({
    queryKey: qk.rules.history(id),
    queryFn: ({ signal }) => api.get('/api/rules/{rule_id}/history', { params: { rule_id: id }, signal }),
    enabled: useSignedIn() && Boolean(id),
  })
}

export function useRuleCostReports(id: string) {
  return useQuery({
    queryKey: qk.rules.costReports(id),
    queryFn: ({ signal }) => api.get('/api/rules/{rule_id}/cost-reports', { params: { rule_id: id }, signal }),
    enabled: useSignedIn() && Boolean(id),
  })
}

export function usePeople() {
  return useQuery({
    queryKey: qk.people,
    queryFn: ({ signal }) => api.get('/api/people', { signal }),
    enabled: useSignedIn(),
    staleTime: 5 * 60_000,
  })
}

export function useDecision(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: DecisionInput) => api.post('/api/rules/{rule_id}/decision', { params: { rule_id: id }, body }),
    onSuccess: async (detail) => {
      qc.setQueryData(qk.rules.detail(id), detail)
      await invalidateRuleState(qc)
    },
  })
}

export function useRevive(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { reason: string; months: number }) =>
      api.post('/api/rules/{rule_id}/revive', { params: { rule_id: id }, body }),
    onSuccess: async (detail) => {
      qc.setQueryData(qk.rules.detail(id), detail)
      await invalidateRuleState(qc)
    },
  })
}

export function useRequestRevival(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (reason: string) =>
      api.post('/api/rules/{rule_id}/revival-request', { params: { rule_id: id }, body: { reason } }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: qk.rules.history(id) })
    },
  })
}

export function useReassign(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (ownerId: string) =>
      api.post('/api/rules/{rule_id}/reassign', { params: { rule_id: id }, body: { owner_id: ownerId } }),
    onSuccess: async (detail) => {
      qc.setQueryData(qk.rules.detail(id), detail)
      await invalidateRuleState(qc)
    },
  })
}

// ---------------------------------------------------------------- dashboard, inbox, notifications
export function useDashboard() {
  return useQuery({
    queryKey: qk.dashboard,
    queryFn: ({ signal }) => api.get('/api/dashboard', { signal }),
    enabled: useSignedIn(),
  })
}

export function useInbox() {
  return useQuery({
    queryKey: qk.inbox,
    queryFn: ({ signal }) => api.get('/api/inbox', { signal }),
    enabled: useSignedIn(),
  })
}

export function useNotifications() {
  return useQuery({
    queryKey: qk.notifications,
    queryFn: ({ signal }) => api.get('/api/notifications', { signal }),
    enabled: useSignedIn(),
    refetchInterval: 60_000,
    meta: { silent: true },
  })
}

export function useMarkRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.post('/api/notifications/{notification_id}/read', { params: { notification_id: id } }),
    onSuccess: async (list) => {
      qc.setQueryData(qk.notifications, list)
      await qc.invalidateQueries({ queryKey: qk.inbox })
    },
  })
}

export function useMarkAllRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post('/api/notifications/read-all'),
    onSuccess: async (list) => {
      qc.setQueryData(qk.notifications, list)
      await qc.invalidateQueries({ queryKey: qk.inbox })
    },
  })
}

export function useEmailPreview(id: string | null) {
  return useQuery({
    queryKey: ['notifications', 'email', id],
    queryFn: ({ signal }) =>
      api.get('/api/notifications/{notification_id}/email', { params: { notification_id: id ?? '' }, signal }),
    enabled: useSignedIn() && Boolean(id),
  })
}

// ---------------------------------------------------------------- cost reports
export function useReportOptions() {
  return useQuery({
    queryKey: qk.reports.options,
    queryFn: ({ signal }) => api.get('/api/cost-reports/options', { signal }),
    enabled: useSignedIn(),
  })
}

export function useMyReports() {
  return useQuery({
    queryKey: qk.reports.mine,
    queryFn: ({ signal }) => api.get('/api/cost-reports/mine', { signal }),
    enabled: useSignedIn(),
  })
}

export function useCreateReport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['CostReportIn']) => api.post('/api/cost-reports', { body }),
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: qk.reports.mine }),
        qc.invalidateQueries({ queryKey: qk.rules.all }),
        qc.invalidateQueries({ queryKey: qk.dashboard }),
      ])
    },
  })
}

// ---------------------------------------------------------------- time machine
export function useTimeMachine() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { days?: number; to?: string }) => api.post('/api/admin/time-machine', { body }),
    onSuccess: async (result: TimeMachineResult) => {
      publishLapseMoment(result)
      await qc.invalidateQueries({ queryKey: qk.today })
      await invalidateRuleState(qc)
    },
  })
}

export function useResetDemo() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.post('/api/admin/reset-demo'),
    onSuccess: async () => {
      publishLapseMoment(null)
      await qc.invalidateQueries({ queryKey: qk.today })
      await invalidateRuleState(qc)
    },
  })
}
