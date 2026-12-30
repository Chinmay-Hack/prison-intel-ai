import { useQuery } from '@tanstack/react-query'
import { Play } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { SimulatedLabel } from '@/features/live/live-label'
import { StartModal } from '@/features/live/start-modal'
import { api } from '@/lib/api'
import { list } from '@/lib/format'
import { TELEPHONE_STATUS_LABEL } from '@/lib/labels'
import type { Telephone } from '@/lib/types'

/** Prerecorded conversations, kept apart from real calls. */
export default function DemoPage() {
  const [playing, setPlaying] = useState<Telephone>()
  const { data, error, refetch } = useQuery({
    queryKey: ['telephones', { demo: true }],
    queryFn: () => api.telephones(),
    refetchInterval: 5000,
  })
  const phones = data?.items.filter((phone) => phone.is_active)
  return (
    <div className="space-y-5">
      <div>
        <SimulatedLabel />
        <h1 className="mt-3 text-[22px] font-semibold tracking-tight">Demo and Testing</h1>
        <p className="max-w-3xl text-muted-foreground">
          Plays a stored conversation as if a call were happening, to test the analysis without two
          people. Nobody is on the line. Real calls between two phones start under{' '}
          <Link to="/live" className="text-primary hover:underline">
            Live Monitoring
          </Link>
          .
        </p>
      </div>
      <Card>
        <CardHeader title="Play on a telephone station" description="The result appears in Live Monitoring" />
        {error && !data ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : !phones ? (
          <Skeleton className="mx-5 mb-5 h-40" />
        ) : phones.length === 0 ? (
          <EmptyState>
            <p>No telephone is active.</p>
          </EmptyState>
        ) : (
          <ul className="divide-y border-t">
            {phones.map((phone) => (
              <li key={phone.code} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <div className="min-w-0">
                  <p className="font-mono font-semibold">{phone.code}</p>
                  <p className="text-[13px] text-muted-foreground">
                    {list(phone.prison, phone.block, phone.location)}
                  </p>
                </div>
                {phone.call ? (
                  <Button asChild size="sm" variant="outline">
                    <Link to={`/live/${phone.call.code}`}>Open the call</Link>
                  </Button>
                ) : phone.status === 'idle' && phone.monitoring_authorized ? (
                  <Button
                    size="sm"
                    variant="outline"
                    aria-label={`Play a recording on ${phone.code}`}
                    onClick={() => setPlaying(phone)}
                  >
                    <Play /> Play a recording
                  </Button>
                ) : (
                  <p className="text-[13px] text-muted-foreground">
                    {phone.monitoring_authorized
                      ? TELEPHONE_STATUS_LABEL[phone.status]
                      : 'Monitoring is not authorized'}
                  </p>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {playing && <StartModal telephone={playing} onClose={() => setPlaying(undefined)} />}
    </div>
  )
}
