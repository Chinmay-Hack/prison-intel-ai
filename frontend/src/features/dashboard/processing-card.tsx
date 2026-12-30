import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { languageLabel } from '@/lib/labels'
import type { DashboardOverview } from '@/lib/types'

/** Follows audio from intake to a decision, then shows how the processing performed. */
export function ProcessingCard({ data }: { data: DashboardOverview | undefined }) {
  if (!data)
    return (
      <Card>
        <CardHeader title="Processing" description="Loading" />
        <Skeleton className="mx-5 mb-5 h-56" />
      </Card>
    )

  const { kpis, processing } = data
  const alerts = kpis.total_alerts.value
  const steps = [
    { label: 'Recordings analyzed', value: kpis.recordings_analyzed.value },
    { label: 'Alerts raised', value: alerts },
    { label: 'Reviewed by an officer', value: alerts - kpis.pending_reviews.value },
    { label: 'Resolved', value: kpis.resolved.value },
  ]
  const largest = Math.max(1, ...steps.map((step) => step.value))
  const spoken = processing.languages.reduce((sum, item) => sum + item.count, 0)
  const waiting = processing.queued + processing.processing

  return (
    <Card>
      <CardHeader title="Processing" description="From audio to an officer's decision" />
      <div className="grid gap-x-10 gap-y-6 px-5 pb-5 md:grid-cols-2">
        <ol className="space-y-3.5">
          {steps.map(({ label, value }) => (
            <li key={label}>
              <p className="flex justify-between text-[13px]">
                <span>{label}</span>
                <span className="font-medium tabular-nums">{value}</span>
              </p>
              <div aria-hidden className="mt-1 h-2 rounded-r-sm bg-muted">
                <div
                  className="h-full rounded-r-sm bg-chart"
                  style={{ width: `${(value / largest) * 100}%` }}
                />
              </div>
            </li>
          ))}
        </ol>
        <dl className="divide-y text-[13px] [&>div]:flex [&>div]:justify-between [&>div]:gap-4 [&>div]:py-2 [&>div:first-child]:pt-0 [&_dd]:text-right [&_dd]:font-medium [&_dd]:tabular-nums [&_dt]:text-muted-foreground">
          <div>
            <dt>Audio processed</dt>
            <dd>{processing.audio_hours} hours</dd>
          </div>
          <div>
            <dt>Typical processing time</dt>
            <dd>
              {processing.median_processing_seconds === null
                ? 'No data'
                : `${processing.median_processing_seconds} s`}
            </dd>
          </div>
          <div>
            <dt>Speed</dt>
            <dd>
              {processing.speed_factor === null
                ? 'No data'
                : `${processing.speed_factor}× faster than playback`}
            </dd>
          </div>
          <div>
            <dt>Waiting or running</dt>
            <dd>{waiting}</dd>
          </div>
          <div>
            <dt>Failed</dt>
            <dd>{processing.failed}</dd>
          </div>
          <div>
            <dt>Languages</dt>
            <dd>
              {spoken
                ? processing.languages
                    .map(({ language, count }) => `${languageLabel(language)} ${count}`)
                    .join(', ')
                : 'No data'}
            </dd>
          </div>
        </dl>
      </div>
    </Card>
  )
}
