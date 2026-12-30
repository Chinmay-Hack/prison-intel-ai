import { SIDE_LABEL, sideOf } from '@/lib/labels'
import type { Side } from '@/lib/types'
import { cn } from '@/lib/utils'

const LOOK: Record<Side, string> = {
  prison: 'bg-navy-800 text-white',
  visitor: 'border border-navy-600 bg-card text-navy-700',
  speaker_1: 'bg-secondary text-secondary-foreground',
  speaker_2: 'border border-input bg-card text-secondary-foreground',
  unknown: 'border border-dashed border-input text-muted-foreground',
}

/** Which end of the line a passage came from. It names a side or a voice, never a person. */
export function Speaker({ value, className }: { value: string; className?: string }) {
  const side = sideOf(value)
  return (
    <span
      className={cn(
        'inline-block rounded-sm px-1.5 text-[12px] leading-5 font-medium whitespace-nowrap',
        side ? LOOK[side] : 'bg-muted text-muted-foreground',
        className,
      )}
    >
      {side ? SIDE_LABEL[side] : value}
    </span>
  )
}
