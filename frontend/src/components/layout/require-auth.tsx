import { ShieldAlertIcon } from 'lucide-react'
import { useEffect } from 'react'
import { Link, Navigate, Outlet, useLocation, useNavigate } from 'react-router'
import { LogoMark } from '@/components/brand/logo'
import { Button } from '@/components/ui/button'
import { takePostLoginPath } from '@/lib/auth/msal'
import { signOut, useAuth } from '@/lib/auth/session'
import { hasRole, type Role, useMe } from '@/lib/me'
import { queryClient, setUnauthorizedHandler } from '@/lib/query'
import { EmptyState } from './page'

export function FullPageLoader() {
  return (
    <div className="flex min-h-dvh items-center justify-center" role="status" aria-label="Loading Chesterton">
      <LogoMark className="size-10 animate-pulse" />
    </div>
  )
}

/** Signed-in guard for the app shell. Server routes enforce permissions independently. */
export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { signedIn } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const me = useMe()

  useEffect(() => {
    // Microsoft redirects back to the registered URI (default "/"): continue to the page that was requested.
    const target = takePostLoginPath()
    if (target && target !== location.pathname + location.search) void navigate(target, { replace: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      queryClient.clear()
      void signOut().then(() => navigate('/login', { replace: true }))
    })
  }, [navigate])

  if (!signedIn) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  if (me.isPending) return <FullPageLoader />
  if (me.isError) {
    return (
      <div className="flex min-h-dvh items-center justify-center p-6">
        <EmptyState
          icon={ShieldAlertIcon}
          title="We couldn't load your account"
          description={me.error.message}
          action={
            <div className="flex gap-2">
              <Button onClick={() => void me.refetch()}>Try again</Button>
              <Button variant="secondary" onClick={() => void signOut()}>
                Sign out
              </Button>
            </div>
          }
        />
      </div>
    )
  }
  return children
}

/** Role gate for owner/admin areas (cosmetic; the API re-checks every request). */
export function RoleGate({ roles }: { roles: Role[] }) {
  const { data: me } = useMe()
  if (!hasRole(me, ...roles)) {
    return (
      <EmptyState
        icon={ShieldAlertIcon}
        title="This area isn't available to your role"
        description={`It needs the ${roles.join(' or ')} role. You're signed in as ${me?.user.role ?? 'unknown'}.`}
        action={
          <Button asChild variant="secondary">
            <Link to="/dashboard">Back to dashboard</Link>
          </Button>
        }
      />
    )
  }
  return <Outlet />
}
