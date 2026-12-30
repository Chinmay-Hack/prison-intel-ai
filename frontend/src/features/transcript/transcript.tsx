import { ChevronDown, ChevronUp } from 'lucide-react'
import { memo, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { EmptyState } from '@/components/feedback'
import { SearchBox } from '@/components/search-box'
import { Speaker } from '@/components/speaker'
import { Translation } from '@/components/translation'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { formatDuration, plural } from '@/lib/format'
import { languageLabel } from '@/lib/labels'
import type { Priority, TranscriptLine } from '@/lib/types'
import { cn } from '@/lib/utils'

const EDGE: Record<Priority, string> = {
  critical: 'border-l-critical bg-critical-soft',
  high: 'border-l-high bg-high-soft',
  medium: 'border-l-medium bg-medium-soft',
  low: 'border-l-low bg-low-soft',
}

const matches = (line: TranscriptLine, term: string) =>
  [line.text, line.translation].some((text) => text?.toLowerCase().includes(term))

export function Transcript({
  lines,
  language,
  evidence,
  active,
  focused,
  onSelect,
}: {
  lines: TranscriptLine[]
  language: string | null
  /** Line number to the priority of the finding that cites it. */
  evidence: Map<number, Priority>
  /** Line being played. */
  active: number | null
  /** Line to bring into view, for example when a finding is chosen. */
  focused: number | null
  /** Missing when there is no audio to play. */
  onSelect?: (line: TranscriptLine) => void
}) {
  const [search, setSearch] = useState('')
  const [chosen, setChosen] = useState(0)
  const list = useRef<HTMLOListElement>(null)
  const term = search.toLowerCase()
  const hits = useMemo(
    () => (term ? lines.filter((line) => matches(line, term)).map((line) => line.position) : []),
    [lines, term],
  )
  const hit = hits.length ? hits[chosen % hits.length] : null
  const find = useCallback((value: string) => {
    setSearch(value)
    setChosen(0)
  }, [])

  // Scrolls the list only, so the player above stays where it is.
  const reveal = useCallback((position: number | null) => {
    const box = list.current
    const row = position === null ? null : box?.querySelector<HTMLElement>(`[data-line="${position}"]`)
    if (!box || !row) return
    const top = row.offsetTop - box.offsetTop
    if (top < box.scrollTop || top + row.offsetHeight > box.scrollTop + box.clientHeight)
      box.scrollTo({ top: top - box.clientHeight / 3, behavior: 'smooth' })
  }, [])
  useEffect(() => reveal(active), [reveal, active])
  useEffect(() => reveal(focused), [reveal, focused])
  useEffect(() => reveal(hit), [reveal, hit])

  const step = (by: number) => setChosen((now) => (now + by + hits.length) % hits.length)

  return (
    <Card>
      <CardHeader
        title="Transcript"
        description={
          onSelect ? 'Select a line to play it. Shaded lines are evidence.' : 'Shaded lines are evidence.'
        }
        action={
          <div className="flex items-center gap-1.5">
            {term && (
              <>
                <span role="status" className="text-[13px] whitespace-nowrap text-muted-foreground">
                  {hits.length ? `${(chosen % hits.length) + 1} of ${hits.length}` : 'No match'}
                </span>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Previous match"
                  disabled={hits.length < 2}
                  onClick={() => step(-1)}
                >
                  <ChevronUp />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Next match"
                  disabled={hits.length < 2}
                  onClick={() => step(1)}
                >
                  <ChevronDown />
                </Button>
              </>
            )}
            <SearchBox
              value={search}
              onChange={find}
              label="Search this transcript"
              placeholder="Search this transcript"
              className="w-56"
            />
          </div>
        }
      />
      {lines.length === 0 ? (
        <EmptyState>
          <p>No speech was found in this recording.</p>
        </EmptyState>
      ) : (
        <ol
          ref={list}
          aria-label={plural(lines.length, 'line')}
          className="relative max-h-[60vh] min-h-48 divide-y overflow-y-auto border-t"
        >
          {lines.map((line) => (
            <TranscriptRow
              key={line.position}
              line={line}
              language={language}
              priority={evidence.get(line.position)}
              isActive={line.position === active}
              isFocused={line.position === focused || line.position === hit}
              term={term}
              onSelect={onSelect}
            />
          ))}
        </ol>
      )}
    </Card>
  )
}

export const TranscriptRow = memo(function TranscriptRow({
  line,
  language,
  priority,
  isActive,
  isFocused = false,
  term = '',
  onSelect,
}: {
  line: TranscriptLine
  language: string | null
  priority?: Priority
  isActive: boolean
  isFocused?: boolean
  term?: string
  onSelect?: (line: TranscriptLine) => void
}) {
  const content = (
    <>
      <span className="pt-px font-mono text-[13px] text-muted-foreground tabular-nums">
        {formatDuration(line.start_seconds)}
      </span>
      <span className="min-w-0">
        {line.speaker && (
          <span className="mb-0.5 flex flex-wrap items-center gap-2 text-[13px] text-muted-foreground">
            <Speaker value={line.speaker} />
            {line.written_in.length > 0 && line.written_in.map(languageLabel).join(' + ')}
          </span>
        )}
        <span
          lang={line.language ?? language ?? undefined}
          className={cn('block text-[15px]', isActive && 'font-medium')}
        >
          <Highlighted text={line.text} term={term} />
        </span>
        {line.translation && (
          <span className="mt-0.5 block text-muted-foreground">
            <Translation>
              <Highlighted text={line.translation} term={term} />
            </Translation>
          </span>
        )}
        {priority && <span className="sr-only">Cited as evidence</span>}
      </span>
    </>
  )
  const look = cn(
    'grid w-full grid-cols-[3.5rem_1fr] gap-3 border-l-3 border-l-transparent px-4 py-3 text-left',
    priority && EDGE[priority],
    isActive && 'shadow-[inset_0_0_0_2px_var(--color-primary)]',
    isFocused && !isActive && 'shadow-[inset_0_0_0_2px_var(--color-navy-300)]',
  )
  return (
    <li data-line={line.position}>
      {onSelect ? (
        <button
          type="button"
          aria-current={isActive || undefined}
          onClick={() => onSelect(line)}
          className={cn(look, !priority && 'hover:bg-accent')}
        >
          {content}
        </button>
      ) : (
        <div className={look}>{content}</div>
      )}
    </li>
  )
})

function Highlighted({ text, term }: { text: string; term: string }): ReactNode {
  if (!term) return text
  const parts: ReactNode[] = []
  const lower = text.toLowerCase()
  let from = 0
  for (let at = lower.indexOf(term); at !== -1; at = lower.indexOf(term, from)) {
    parts.push(
      text.slice(from, at),
      <mark key={at} className="rounded-[2px] bg-medium/45 text-inherit">
        {text.slice(at, at + term.length)}
      </mark>,
    )
    from = at + term.length
  }
  return [...parts, text.slice(from)]
}
