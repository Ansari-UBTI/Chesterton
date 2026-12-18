import { ConstructionIcon } from 'lucide-react'
import { Link } from 'react-router'
import { EmptyState, PageHeader } from '@/components/layout/page'
import { Button } from '@/components/ui/button'

export function ComingSoon({ title, description, phase }: { title: string; description: string; phase: number }) {
  return (
    <>
      <PageHeader title={title} description={description} />
      <EmptyState
        icon={ConstructionIcon}
        title={`Arrives in Phase ${phase}`}
        description="The route, guard and layout are in place; the screen itself is built in a later phase."
        action={
          <Button asChild variant="secondary">
            <Link to="/dashboard">Back to dashboard</Link>
          </Button>
        }
      />
    </>
  )
}
