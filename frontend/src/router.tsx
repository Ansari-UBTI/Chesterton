import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'
import { AppShell } from '@/components/layout/app-shell'
import { RequireAuth, RoleGate } from '@/components/layout/require-auth'
import { NotFound, RouteError } from '@/components/layout/route-error'
import type { RouteHandle } from '@/components/layout/top-bar'

/** Placeholder screen for routes built in later phases (still lazy-loaded). */
function later(title: string, description: string, phase: number): RouteObject['lazy'] {
  return async () => {
    const { ComingSoon } = await import('@/routes/coming-soon')
    return { Component: () => <ComingSoon title={title} description={description} phase={phase} /> }
  }
}

const h = (crumb: string): RouteHandle => ({ crumb })

export const router = createBrowserRouter([
  { path: '/login', lazy: () => import('@/routes/login'), errorElement: <RouteError /> },
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    errorElement: <RouteError />,
    children: [
      {
        errorElement: <RouteError />,
        children: [
          { index: true, element: <Navigate to="/dashboard" replace /> },
          { path: 'dashboard', handle: h('Dashboard'), lazy: () => import('@/routes/dashboard') },
          {
            path: 'rules',
            handle: h('Rules'),
            children: [
              { index: true, lazy: later('Rules register', 'Every rule, its owner, reason and expiry.', 3) },
              {
                path: 'import',
                handle: h('Rule Finder'),
                element: <RoleGate roles={['owner']} />,
                children: [
                  { index: true, lazy: later('Rule Finder', 'Find rules hiding in old memos and import them.', 4) },
                ],
              },
              { path: ':id', handle: h('Rule'), lazy: later('Rule detail', 'Scorecard, fence map, history.', 3) },
            ],
          },
          {
            path: 'report',
            handle: h('Report cost'),
            lazy: later('Report cost', 'Tell us what a rule cost you, in plain English.', 3),
          },
          {
            path: 'quotes',
            handle: h('Quote Workbench'),
            lazy: later('Quote Workbench', 'Price a tenant and see each rule in the waterfall.', 5),
          },
          {
            path: 'campus',
            handle: h('Campus'),
            lazy: later('DLF Porur campus', 'Blocks 1–10 and The Hub, floor by floor.', 5),
          },
          {
            path: 'graph',
            handle: h('Knowledge Graph'),
            lazy: later('Knowledge Graph', 'Rules, people, memos, claims and model factors.', 5),
          },
          { path: 'inbox', handle: h('Inbox'), lazy: later('Inbox', 'Rules that need you, and notifications.', 3) },
          {
            path: 'admin',
            handle: h('Admin'),
            element: <RoleGate roles={['admin']} />,
            children: [
              { index: true, element: <Navigate to="/admin/usage" replace /> },
              {
                path: 'usage',
                handle: h('Usage & Metrics'),
                lazy: later('Usage & Metrics', 'Tokens, cost, latency and traces.', 6),
              },
              {
                path: 'traces/:id',
                handle: h('Trace'),
                lazy: later('Trace', 'Span waterfall for one request.', 6),
              },
              { path: 'users', handle: h('Users & roles'), lazy: later('Users & roles', 'Identities ↔ personas.', 6) },
              {
                path: 'settings',
                handle: h('Settings'),
                lazy: later('Settings', 'Model pricing, USD→INR rate, expiring window.', 6),
              },
            ],
          },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
])
