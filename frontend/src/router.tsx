import { createBrowserRouter, Navigate } from 'react-router'
import { AppShell } from '@/components/layout/app-shell'
import { FullPageLoader, RequireAuth, RoleGate } from '@/components/layout/require-auth'
import { NotFound, RouteError } from '@/components/layout/route-error'
import type { RouteHandle } from '@/components/layout/top-bar'

const h = (crumb: string): RouteHandle => ({ crumb })

export const router = createBrowserRouter([
  {
    path: '/login',
    lazy: () => import('@/routes/login'),
    errorElement: <RouteError />,
    hydrateFallbackElement: <FullPageLoader />,
  },
  {
    path: '/',
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    errorElement: <RouteError />,
    hydrateFallbackElement: <FullPageLoader />,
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
              { index: true, lazy: () => import('@/routes/rules/index') },
              {
                path: 'import',
                handle: h('Rule Finder'),
                element: <RoleGate roles={['owner']} />,
                children: [
                  { index: true, lazy: () => import('@/routes/rules/import') },
                ],
              },
              { path: ':id', handle: h('Rule'), lazy: () => import('@/routes/rules/detail') },
            ],
          },
          { path: 'report', handle: h('Report cost'), lazy: () => import('@/routes/report') },
          {
            path: 'quotes',
            handle: h('Quote Workbench'),
            lazy: () => import('@/routes/quotes'),
          },
          {
            path: 'campus',
            handle: h('Campus'),
            lazy: () => import('@/routes/campus'),
          },
          {
            path: 'graph',
            handle: h('Knowledge Graph'),
            lazy: () => import('@/routes/graph'),
          },
          { path: 'inbox', handle: h('Inbox'), lazy: () => import('@/routes/inbox') },
          {
            path: 'admin',
            handle: h('Admin'),
            element: <RoleGate roles={['admin']} />,
            children: [
              { index: true, element: <Navigate to="/admin/usage" replace /> },
              {
                path: 'usage',
                handle: h('Usage & Metrics'),
                lazy: () => import('@/routes/admin/usage'),
              },
              {
                path: 'traces/:id',
                handle: h('Trace'),
                lazy: () => import('@/routes/admin/trace'),
              },
              { path: 'users', handle: h('Users & roles'), lazy: () => import('@/routes/admin/users') },
              {
                path: 'settings',
                handle: h('Settings'),
                lazy: () => import('@/routes/admin/settings'),
              },
            ],
          },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
])
