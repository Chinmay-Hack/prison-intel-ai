import {
  ArrowUpRight,
  Check,
  CircleCheck,
  CircleDot,
  CircleQuestionMark,
  CircleX,
  Eye,
  Hourglass,
  UserSearch,
} from 'lucide-react'
import {
  INCIDENT_STATUS_LABEL,
  PRIORITY_LABEL,
  REVIEW_STATUS_LABEL,
  STATUS_LABEL,
  VERDICT_LABEL,
} from '@/lib/labels'
import {
  type AlertStatus,
  type IncidentStatus,
  PRIORITIES,
  type Priority,
  type ReviewStatus,
  type Verdict,
} from '@/lib/types'
import { cn } from '@/lib/utils'

const PRIORITY_STYLE: Record<Priority, { soft: string; solid: string }> = {
  critical: { soft: 'bg-critical-soft', solid: 'bg-critical' },
  high: { soft: 'bg-high-soft', solid: 'bg-high' },
  medium: { soft: 'bg-medium-soft', solid: 'bg-medium' },
  low: { soft: 'bg-low-soft', solid: 'bg-low' },
}

/** Four-step level meter, so priority reads without relying on colour. */
export function PriorityBadge({ priority }: { priority: Priority }) {
  const level = PRIORITIES.length - PRIORITIES.indexOf(priority)
  const { soft, solid } = PRIORITY_STYLE[priority]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-sm px-1.5 py-0.5 text-xs font-medium whitespace-nowrap',
        soft,
      )}
    >
      <span aria-hidden className="flex items-end gap-px">
        {[1, 2, 3, 4].map((step) => (
          <span
            key={step}
            className={cn('w-0.75 rounded-[1px]', step <= level ? solid : 'bg-foreground/15')}
            style={{ height: 3 + step * 2 }}
          />
        ))}
      </span>
      {PRIORITY_LABEL[priority]}
    </span>
  )
}

const STATUS_ICON = {
  pending: CircleDot,
  acknowledged: Eye,
  escalated: ArrowUpRight,
  resolved: Check,
} satisfies Record<AlertStatus, unknown>

export function StatusLabel({ status }: { status: AlertStatus }) {
  const Icon = STATUS_ICON[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-[13px] whitespace-nowrap',
        status === 'pending' && 'font-medium',
        status === 'resolved' && 'text-muted-foreground',
      )}
    >
      <Icon
        aria-hidden
        className={cn(
          'size-3.5',
          status === 'pending' && 'text-primary',
          status === 'escalated' && 'text-high',
          status === 'resolved' && 'text-ok',
        )}
      />
      {STATUS_LABEL[status]}
    </span>
  )
}

const INCIDENT_ICON = {
  open: CircleDot,
  in_progress: UserSearch,
  resolved: Check,
} satisfies Record<IncidentStatus, unknown>

export function IncidentStatusLabel({
  status,
  waiting = false,
}: {
  status: IncidentStatus
  /** An officer asked to close it, and the superintendent has not decided yet. */
  waiting?: boolean
}) {
  const Icon = waiting ? Hourglass : INCIDENT_ICON[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-[13px] whitespace-nowrap',
        status === 'open' && 'font-medium',
        status === 'resolved' && 'text-muted-foreground',
      )}
    >
      <Icon
        aria-hidden
        className={cn('size-3.5', status === 'resolved' ? 'text-ok' : 'text-primary')}
      />
      {waiting ? 'Waiting for approval' : INCIDENT_STATUS_LABEL[status]}
    </span>
  )
}

/** How far a person has checked it. Only an officer's finding changes this. */
export function ReviewStatusLabel({ status }: { status: ReviewStatus }) {
  return (
    <span
      className={cn(
        'inline-block rounded-sm border px-1.5 text-[12px] leading-5 font-medium whitespace-nowrap',
        status === 'ai_observation' && 'border-dashed border-navy-300 text-muted-foreground',
        status === 'requires_review' && 'border-navy-600 text-navy-700',
        status === 'officer_verified' && 'border-navy-800 bg-navy-800 text-white',
        status === 'not_substantiated' && 'text-muted-foreground',
      )}
    >
      {REVIEW_STATUS_LABEL[status]}
    </span>
  )
}

const VERDICT_ICON = {
  confirmed: CircleCheck,
  not_confirmed: CircleX,
  unclear: CircleQuestionMark,
} satisfies Record<Verdict, unknown>

/** One colour for every conclusion: it is a record of a review, not a verdict on a person. */
export function VerdictLabel({ verdict, className }: { verdict: Verdict; className?: string }) {
  const Icon = VERDICT_ICON[verdict]
  return (
    <span className={cn('inline-flex items-center gap-1.5 whitespace-nowrap', className)}>
      <Icon aria-hidden className="size-3.5 text-navy-600" />
      {VERDICT_LABEL[verdict]}
    </span>
  )
}
