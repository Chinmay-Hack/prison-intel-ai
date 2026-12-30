import { useEffect, useMemo, useRef } from 'react'
import { EmptyState } from '@/components/feedback'
import { Card, CardHeader } from '@/components/ui/card'
import { isOver, type LiveSession } from '@/features/live/use-live-session'
import { TranscriptRow } from '@/features/transcript/transcript'
import { list, plural } from '@/lib/format'
import { languageLabel } from '@/lib/labels'
import { PRIORITIES, type Priority } from '@/lib/types'

/** How close to the end the reader must be for the list to keep following new lines. */
const NEAR_END = 120

export function LiveTranscript({ session }: { session: LiveSession }) {
  const { lines, draft, alerts, language, languages, channels } = session
  const apart = channels.length > 1 || session.kind === 'two_phones'
  const box = useRef<HTMLDivElement>(null)
  const follows = useRef(true)
  const evidence = useMemo(() => {
    const cited = new Map<number, Priority>()
    for (const priority of PRIORITIES.toReversed())
      for (const alert of alerts)
        if (alert.priority === priority) for (const line of alert.lines) cited.set(line, priority)
    return cited
  }, [alerts])

  useEffect(() => {
    if (follows.current) box.current?.scrollTo({ top: box.current.scrollHeight, behavior: 'smooth' })
  }, [lines.length, draft])

  return (
    <Card>
      <CardHeader
        title="Transcript"
        description={list(
          languages.length
            ? languages.map(languageLabel).join(' + ')
            : language
              ? languageLabel(language)
              : 'Language not known yet',
          plural(lines.length, 'line'),
        )}
        action={
          <p className="max-w-64 text-[13px] text-muted-foreground">
            {apart
              ? 'Each side has its own channel, in the order it was said.'
              : channels[0]?.attribution === 'voice_separation'
                ? 'Voices are estimated from one mixed channel.'
                : 'Voices are not told apart.'}{' '}
            Shaded lines are evidence.
          </p>
        }
      />
      {lines.length === 0 && !draft ? (
        <EmptyState className="border-t">
          <p>
            {isOver(session)
              ? 'No speech was transcribed.'
              : 'The first line appears a few seconds into the conversation.'}
          </p>
        </EmptyState>
      ) : (
        <div
          ref={box}
          onScroll={({ currentTarget: { scrollHeight, scrollTop, clientHeight } }) => {
            follows.current = scrollHeight - scrollTop - clientHeight < NEAR_END
          }}
          className="relative max-h-[62vh] min-h-48 overflow-y-auto border-t"
        >
          <ol aria-label={plural(lines.length, 'line')} aria-live="polite" className="divide-y">
            {lines.map((line) => (
              <TranscriptRow
                key={line.position}
                line={line}
                language={language}
                priority={evidence.get(line.position)}
                isActive={false}
              />
            ))}
          </ol>
          {draft && (
            <div className="grid grid-cols-[3.5rem_1fr] gap-3 border-t border-l-3 border-l-transparent px-4 py-3 text-muted-foreground">
              <span className="pt-px text-[13px]">Now</span>
              <p lang={language ?? undefined} className="text-[15px]">
                {draft}
                <span aria-hidden> …</span>
              </p>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
