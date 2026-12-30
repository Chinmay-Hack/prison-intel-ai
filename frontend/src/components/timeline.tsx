import type { ReactNode } from 'react'
import { formatDateTime } from '@/lib/format'

export interface TimelineItem {
  id: number
  actor: string
  /** What the person did, continuing the sentence that starts with their name. */
  text: ReactNode
  note: string | null
  at: string
}

/** History, newest first. */
export function Timeline({ items }: { items: TimelineItem[] }) {
  return (
    <ol className="space-y-4 border-l pl-5">
      {items.toReversed().map((item) => (
        <li key={item.id} className="relative">
          <span
            aria-hidden
            className="absolute top-1.5 -left-[25px] size-2.25 rounded-full bg-navy-600 ring-4 ring-card"
          />
          <p>
            <span className="font-medium">{item.actor}</span> {item.text}
          </p>
          {item.note && (
            <p className="text-[13px] break-words text-muted-foreground">{item.note}</p>
          )}
          <time dateTime={item.at} className="block text-[13px] text-muted-foreground">
            {formatDateTime(item.at)}
          </time>
        </li>
      ))}
    </ol>
  )
}
