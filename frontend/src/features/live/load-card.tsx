import { useQuery } from '@tanstack/react-query'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { plural } from '@/lib/format'
import type { QueueLoad } from '@/lib/types'

const queue = ({ waiting, busy, longest_wait_seconds: longest }: QueueLoad) =>
  waiting
    ? `${plural(waiting, 'call')} waiting, longest ${Math.round(longest)} s`
    : busy
      ? 'Working, nobody waiting'
      : 'Free'
const seconds = (value: number | null) => (value === null ? 'No data yet' : `${value.toFixed(1)} s`)

/** What the shared speech and AI models are doing right now. */
export function LoadCard() {
  const { data, error } = useQuery({
    queryKey: ['live-load'],
    queryFn: api.liveLoad,
    refetchInterval: 3000,
  })
  const items: [string, string][] = data
    ? [
        ['Transcription queue', queue(data.speech)],
        ['AI queue', queue(data.analysis)],
        ['Transcription delay, last 10 min', seconds(data.speech_delay_average)],
        ['AI time per reading, last 10 min', seconds(data.analysis_seconds_average)],
        ['Calls being processed', `${data.calls.length} of ${data.max_sessions} allowed`],
        ['Recordings waiting', String(data.recordings_waiting)],
      ]
    : []
  return (
    <Card>
      <CardHeader
        title="Processing load"
        description="All calls share one speech model and one AI model, so they take turns. Audio waits, it is never dropped."
      />
      {data ? (
        <dl className="grid gap-x-8 gap-y-3 px-5 pb-5 sm:grid-cols-2 lg:grid-cols-4">
          {items.map(([label, value]) => (
            <div key={label}>
              <dt className="text-[13px] text-muted-foreground">{label}</dt>
              <dd className="font-medium tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      ) : error ? (
        <p className="px-5 pb-5 text-muted-foreground">The load cannot be read right now.</p>
      ) : (
        <Skeleton className="mx-5 mb-5 h-20" />
      )}
    </Card>
  )
}
