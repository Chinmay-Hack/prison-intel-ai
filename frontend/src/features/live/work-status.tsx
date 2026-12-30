import { LoaderCircle } from 'lucide-react'
import { workText } from '@/features/live/work-text'
import type { LiveWork } from '@/lib/types'
import { cn } from '@/lib/utils'

export function WorkStatus({ work, className }: { work: LiveWork; className?: string }) {
  const { speech, analysis, late } = workText(work)
  return (
    <div className={cn('space-y-0.5 text-[13px] text-muted-foreground', className)}>
      <Line busy={work.transcribing && !work.speech_queue}>{speech}</Line>
      <Line busy={work.analyzing && !work.analysis_queue}>{analysis}</Line>
      {late && <p className="font-medium text-foreground">{Math.round(work.behind_seconds)} s behind the call. No audio is lost.</p>}
    </div>
  )
}

function Line({ busy, children }: { busy: boolean; children: string }) {
  return (
    <p className="flex items-center gap-1.5">
      {busy ? (
        <LoaderCircle aria-hidden className="size-3.5 animate-spin text-primary" />
      ) : (
        <span aria-hidden className="mx-1 size-1.5 rounded-full bg-navy-300" />
      )}
      {children}
    </p>
  )
}
