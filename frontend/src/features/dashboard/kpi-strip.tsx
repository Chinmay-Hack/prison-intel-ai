import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { plural } from '@/lib/format'
import { PRIORITY_LABEL, PRIORITY_ON_DARK } from '@/lib/labels'
import {
  type AlertStatus,
  type CountWithPrevious,
  type Kpis,
  PRIORITIES,
  type Priority,
} from '@/lib/types'
import { cn } from '@/lib/utils'

const FRAME =
  'grid overflow-hidden rounded-lg border bg-border shadow-card gap-px grid-cols-2 lg:grid-cols-5 wide:grid-cols-[minmax(250px,1.6fr)_repeat(5,1fr)]'
const LEAD = 'col-span-2 lg:col-span-5 wide:col-span-1 wide:row-span-2'

/** One strip, led by the number an officer has to act on. */
export function KpiStrip({
  kpis,
  days,
  onShow,
}: {
  kpis: Kpis | undefined
  days: number
  /** Lists the alerts with this status. */
  onShow: (status: AlertStatus) => void
}) {
  const can = useCan()
  if (!kpis)
    return (
      <div className={FRAME}>
        {Array.from({ length: 11 }, (_, i) => (
          <div key={i} className={cn('bg-card px-4 py-5', i === 0 && LEAD)}>
            <Skeleton className="h-4 w-24" />
            <Skeleton className="mt-3 h-8 w-16" />
            <Skeleton className="mt-3 h-4 w-32" />
          </div>
        ))}
      </div>
    )

  const { pending_reviews: pending, high_priority: high, resolved } = kpis
  return (
    <div className={FRAME}>
      <div className={cn('flex flex-col justify-between gap-4 bg-navy-900 p-5 text-white', LEAD)}>
        <div>
          <h2 className="text-navy-200">Pending reviews</h2>
          <div className="mt-1 flex items-end justify-between gap-3">
            <p className="text-5xl leading-none font-semibold tracking-tight">{pending.value}</p>
            {pending.value > 0 && (
              <Button variant="inverse" size="sm" onClick={() => onShow('pending')}>
                Show most urgent <ArrowRight />
              </Button>
            )}
          </div>
        </div>
        <PriorityBreakdown counts={pending.by_priority} total={pending.value} />
      </div>
      <Stat label="Acknowledged" value={kpis.acknowledged} onShow={() => onShow('acknowledged')}>
        An officer is looking
      </Stat>
      <Stat label="Escalated" value={kpis.escalated} onShow={() => onShow('escalated')}>
        Waiting for the superintendent
      </Stat>
      <Stat label="Resolved" value={resolved.value} onShow={() => onShow('resolved')}>
        {resolved.median_hours_to_resolve === null
          ? 'None resolved yet'
          : `Typically within ${plural(Math.max(1, Math.round(resolved.median_hours_to_resolve)), 'hour')}`}
      </Stat>
      <Stat label="Open incidents" value={kpis.open_incidents}>
        {can('alerts.view') ? (
          <Link to="/incidents" className="text-primary hover:underline">
            All dates, see incidents
          </Link>
        ) : (
          'Across all dates'
        )}
      </Stat>
      <Stat label="Active monitoring" value={kpis.active_sessions}>
        {can('live.view') ? (
          <Link to="/live" className="text-primary hover:underline">
            {kpis.active_sessions ? 'In progress now' : 'See live calls'}
          </Link>
        ) : kpis.active_sessions ? (
          'In progress now'
        ) : (
          'No session running now'
        )}
      </Stat>
      <Stat label="Conversations analyzed" value={kpis.recordings_analyzed.value}>
        <Change {...kpis.recordings_analyzed} days={days} />
      </Stat>
      <Stat label="Total alerts" value={kpis.total_alerts.value}>
        In {plural(kpis.flagged_conversations, 'conversation')}. <Change {...kpis.total_alerts} days={days} />
      </Stat>
      <Stat label="Critical alerts" value={kpis.critical.value}>
        {kpis.critical.open} still open
      </Stat>
      <Stat label="High-priority alerts" value={high.value}>
        Critical included, {high.open} still open
      </Stat>
      <Stat label="Emergency or distress" value={kpis.emergency.value}>
        {kpis.emergency.open} still open
      </Stat>
    </div>
  )
}

function Stat({
  label,
  value,
  onShow,
  children,
}: {
  label: string
  value: number
  onShow?: () => void
  children: ReactNode
}) {
  return (
    <div className="bg-card px-4 py-4">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-muted-foreground">{label}</h2>
        {onShow && value > 0 && (
          <button
            type="button"
            aria-label={`Show ${label.toLowerCase()} alerts`}
            onClick={onShow}
            className="text-[13px] text-primary hover:underline"
          >
            Show
          </button>
        )}
      </div>
      <div>
        <p className="mt-2.5 text-[32px] leading-none font-semibold tracking-tight">
          {value.toLocaleString('en-IN')}
        </p>
        <p className="mt-2 text-[13px] text-muted-foreground">{children}</p>
      </div>
    </div>
  )
}

/** Neutral on purpose: more alerts can mean more trouble or simply better listening. */
function Change({ value, previous, days }: CountWithPrevious & { days: number }) {
  if (previous === null) return 'No earlier data to compare'
  const difference = value - previous
  const period = `previous ${plural(days, 'day')}`
  if (!difference) return `Same as ${period}`
  return `${Math.abs(difference)} ${difference > 0 ? 'more' : 'fewer'} than ${period}`
}

function PriorityBreakdown({ counts, total }: { counts: Record<Priority, number>; total: number }) {
  if (!total) return <p className="text-navy-200">Nothing is waiting in this period.</p>
  return (
    <div>
      <div aria-hidden className="flex h-2 gap-0.5">
        {PRIORITIES.filter((priority) => counts[priority]).map((priority) => (
          <span
            key={priority}
            style={{ flexGrow: counts[priority] }}
            className={cn('basis-0 first:rounded-l-full last:rounded-r-full', PRIORITY_ON_DARK[priority])}
          />
        ))}
      </div>
      <ul className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-navy-200">
        {PRIORITIES.map((priority) => (
          <li key={priority} className="flex items-center gap-1.5">
            <span aria-hidden className={cn('size-2 rounded-full', PRIORITY_ON_DARK[priority])} />
            {PRIORITY_LABEL[priority]}{' '}
            <span className="font-medium text-white tabular-nums">{counts[priority]}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
