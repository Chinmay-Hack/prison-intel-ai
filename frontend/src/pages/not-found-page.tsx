import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'

export function NotFoundPage() {
  return (
    <Card className="max-w-2xl p-6 sm:p-8">
      <h1 className="text-[22px] font-semibold tracking-tight">This page does not exist</h1>
      <p className="mt-1 text-muted-foreground">Check the address, or start from the dashboard.</p>
      <Button asChild className="mt-6">
        <Link to="/dashboard">Go to Command Center</Link>
      </Button>
    </Card>
  )
}
