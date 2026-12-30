import { memo } from 'react'
import { Translation } from '@/components/translation'
import type { LiveSession } from '@/features/live/use-live-session'
import { formatDuration } from '@/lib/format'
import { PHONE_STATE_LABEL, SIDE_HEADING } from '@/lib/labels'
import type { CallPhone, LiveChannel, Side } from '@/lib/types'
import { cn } from '@/lib/utils'

/** Louder than this share of the loudest moment counts as speech for the indicator. */
const AUDIBLE = 0.08
const BARS = 90

/** The two ends of one call beside each other: who is heard now, and the latest words of each. */
export function CallSides({ session, heard }: { session: LiveSession; heard: number }) {
  const { channels, lines, drafts, duration_seconds: duration, phones, state } = session
  // One mixed channel has two voices in it, so each gets a panel, but they share the sound.
  const mixed = channels.length === 1 && channels[0].attribution === 'voice_separation'
  const panels: { side: Side; channel: LiveChannel | null; phone?: CallPhone }[] = phones.length
    ? phones.map((phone) => ({ side: phone.side, channel: null, phone }))
    : mixed
      ? [
          { side: 'speaker_1', channel: null },
          { side: 'speaker_2', channel: null },
        ]
      : channels.map((channel) => ({ side: channel.side, channel }))
  if (!panels.length) return null
  const over = state === 'ended' || state === 'failed'
  const unknown = mixed ? lines.filter((line) => line.speaker === 'unknown').length : 0
  return (
    <div className="space-y-2">
      <div className={cn('grid gap-2', panels.length > 1 && 'sm:grid-cols-2')}>
        {panels.map(({ side, channel, phone }) => {
          const last = lines.findLast((line) => line.speaker === side)
          const draft = drafts.find((item) => item.side === side)?.text
          const peaks = channel?.waveform ?? null
          const now = peaks?.[Math.floor((peaks.length * heard) / (duration || 1))] ?? 0
          const { english, kannada } = SIDE_HEADING[side]
          return (
            <section
              key={side}
              aria-label={english}
              className={cn(
                'min-w-0 rounded-md border p-3',
                side === 'prison' && 'border-t-3 border-t-navy-800',
                side === 'visitor' && 'border-t-3 border-t-navy-300',
              )}
            >
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-[12px] leading-4 font-semibold tracking-wide">
                  {english}
                  <span lang="kn" className="block font-medium tracking-normal text-muted-foreground">
                    {kannada}
                  </span>
                </h3>
                {peaks && state === 'running' && <Speaking on={now > AUDIBLE} />}
                {phone && (
                  <div className="space-y-0.5 text-right">
                    <PhoneState phone={phone} />
                    {phone.state === 'connected' && state === 'running' && (
                      <Speaking on={phone.speaking} />
                    )}
                  </div>
                )}
              </div>
              {phone && !over && <Levels levels={phone.levels} />}
              {peaks && <Activity peaks={peaks} share={heard / (duration || 1)} />}
              <div className="mt-2 min-h-16">
                {last ? (
                  <>
                    <p lang={last.language ?? undefined} className="text-[15px] break-words">
                      <span className="mr-1.5 font-mono text-[12px] text-muted-foreground">
                        {formatDuration(last.start_seconds)}
                      </span>
                      {last.text}
                    </p>
                    {last.translation && (
                      <p className="mt-0.5 text-[13px] text-muted-foreground">
                        <Translation>{last.translation}</Translation>
                      </p>
                    )}
                  </>
                ) : (
                  !draft && <p className="text-[13px] text-muted-foreground">Nothing transcribed yet</p>
                )}
                {draft && (
                  <p className="mt-1 text-[14px] text-muted-foreground">
                    {draft}
                    <span aria-hidden> …</span>
                  </p>
                )}
              </div>
            </section>
          )
        })}
      </div>
      {mixed ? (
        <p className="text-[13px] text-muted-foreground">
          Both people are on one channel, so voices are only estimated.{' '}
          {unknown > 0 && `${unknown} of ${lines.length} lines could not be given to a voice. `}
          Speaker 1 and 2 do not say who is the inmate.
        </p>
      ) : (
        !phones.length &&
        channels.length === 1 && (
          <p className="text-[13px] text-muted-foreground">
            {channels[0].note ?? 'This audio does not say who is speaking.'}
          </p>
        )
      )}
    </div>
  )
}

function PhoneState({ phone: { state } }: { phone: CallPhone }) {
  return (
    <p
      className={cn(
        'text-[12px]',
        state === 'connected' && 'font-medium text-ok',
        state === 'reconnecting' && 'font-medium text-destructive',
        state !== 'connected' && state !== 'reconnecting' && 'text-muted-foreground',
      )}
    >
      {PHONE_STATE_LABEL[state]}
    </p>
  )
}

const NEWEST = 100

/** The sound of the last 25 seconds, the newest on the right. */
function Levels({ levels }: { levels: number[] }) {
  const first = NEWEST - levels.length
  return (
    <svg aria-hidden viewBox={`0 0 ${NEWEST * 4} 40`} preserveAspectRatio="none" className="mt-2 h-7 w-full">
      {Array.from({ length: NEWEST }, (_, i) => {
        const size = i < first ? 1.5 : Math.max(1.5, 38 * levels[i - first])
        return (
          <rect
            key={i}
            x={i * 4 + 0.6}
            y={20 - size / 2}
            width={2.8}
            height={size}
            className={i < first ? 'fill-grid' : 'fill-chart'}
          />
        )
      })}
    </svg>
  )
}

function Speaking({ on }: { on: boolean }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-[12px] whitespace-nowrap',
        on ? 'font-medium text-ok' : 'text-muted-foreground',
      )}
    >
      <span aria-hidden className={cn('size-2 rounded-full', on ? 'bg-ok' : 'bg-input')} />
      {on ? 'Sound now' : 'Silent'}
    </span>
  )
}

/** The sound of this side so far. What has not been heard yet stays empty. */
const Activity = memo(function Activity({ peaks, share }: { peaks: number[]; share: number }) {
  const step = peaks.length / BARS
  return (
    <svg aria-hidden viewBox={`0 0 ${BARS * 4} 40`} preserveAspectRatio="none" className="mt-2 h-7 w-full">
      {Array.from({ length: BARS }, (_, i) => {
        const heardYet = i / BARS <= share
        const from = Math.floor(i * step)
        const peak = heardYet
          ? Math.max(0, ...peaks.slice(from, Math.max(from + 1, Math.floor((i + 1) * step))))
          : 0
        const size = Math.max(1.5, 38 * peak)
        return (
          <rect
            key={i}
            x={i * 4 + 0.6}
            y={20 - size / 2}
            width={2.8}
            height={size}
            className={heardYet ? 'fill-chart' : 'fill-grid'}
          />
        )
      })}
    </svg>
  )
})
