import { CircleCheck, CircleX, LoaderCircle, Pause, Radio, Smartphone, Unplug } from 'lucide-react'
import { liveStateLabel } from '@/lib/labels'
import type { LiveState } from '@/lib/types'
import { cn } from '@/lib/utils'

const LABEL_LOOK =
  'inline-flex items-center gap-2 rounded-sm border px-2.5 py-1 text-[12px] leading-5 font-semibold tracking-wide text-navy-600'

/** A call between two real phones, and what it is not. */
export function PhoneCallLabel({ className }: { className?: string }) {
  return (
    <p className={cn(LABEL_LOOK, 'border-navy-600/60', className)}>
      <Smartphone aria-hidden className="size-3.5 shrink-0" />
      REAL-TIME CALL BETWEEN TWO PHONES — NOT A PRISON OR MOBILE LINE
    </p>
  )
}

/** Shown wherever prerecorded audio is played, so nobody mistakes it for a real call. */
export function SimulatedLabel({ className }: { className?: string }) {
  return (
    <p
      className={cn(
        LABEL_LOOK,
        'border-dashed border-navy-600/60',
        className,
      )}
    >
      <Radio aria-hidden className="size-3.5 shrink-0" />
      SIMULATED LIVE MONITORING — PRERECORDED AUDIO
    </p>
  )
}

const STATE_ICON = {
  waiting: Smartphone,
  running: Radio,
  paused: Pause,
  disconnected: Unplug,
  finishing: LoaderCircle,
  ended: CircleCheck,
  failed: CircleX,
} satisfies Record<LiveState, unknown>

export function LiveStateLabel({
  session,
  className,
}: {
  session: Parameters<typeof liveStateLabel>[0]
  className?: string
}) {
  const Icon = STATE_ICON[session.state]
  return (
    <span className={cn('inline-flex items-center gap-1.5 font-medium whitespace-nowrap', className)}>
      <Icon
        aria-hidden
        className={cn('size-4', session.state === 'finishing' && 'animate-spin')}
      />
      {liveStateLabel(session)}
    </span>
  )
}
