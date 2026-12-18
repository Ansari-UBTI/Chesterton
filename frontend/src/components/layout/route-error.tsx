import { CompassIcon, TriangleAlertIcon } from 'lucide-react'
import { useEffect } from 'react'
import { isRouteErrorResponse, Link, useRouteError } from 'react-router'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/api'
import { EmptyState } from './page'

export function RouteError() {
  const error = useRouteError()
  const notFound = isRouteErrorResponse(error) && error.status === 404
  const message =
    error instanceof ApiError
      ? error.detail
      : error instanceof Error
        ? error.message
        : isRouteErrorResponse(error)
          ? error.statusText
          : 'Unknown error'

  useEffect(() => {
    if (!notFound) toast.error('Something went wrong', { description: message })
  }, [notFound, message])

  return (
    <div className="mx-auto max-w-2xl py-16">
      <EmptyState
        icon={notFound ? CompassIcon : TriangleAlertIcon}
        title={notFound ? 'Page not found' : 'This page hit a snag'}
        description={notFound ? "There's no fence here." : message}
        action={
          <div className="flex gap-2">
            {!notFound && <Button onClick={() => window.location.reload()}>Reload</Button>}
            <Button asChild variant="secondary">
              <Link to="/dashboard">Go to dashboard</Link>
            </Button>
          </div>
        }
      />
    </div>
  )
}

export function NotFound() {
  return (
    <div className="mx-auto max-w-2xl py-16">
      <EmptyState
        icon={CompassIcon}
        title="Page not found"
        description="There's no fence here."
        action={
          <Button asChild variant="secondary">
            <Link to="/dashboard">Go to dashboard</Link>
          </Button>
        }
      />
    </div>
  )
}
