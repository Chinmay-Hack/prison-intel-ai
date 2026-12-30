import { Link } from 'react-router'
import { EmptyState } from '@/components/feedback'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDateTime } from '@/lib/format'
import { CATEGORY_LABEL } from '@/lib/labels'
import type { RecurringPattern } from '@/lib/types'

export function RecurringTable({ rows }: { rows: RecurringPattern[] | undefined }) {
  if (!rows) return <Skeleton className="mx-5 mb-5 h-40" />
  if (rows.length === 0)
    return (
      <EmptyState className="py-8">
        <p>Nothing came up more than once in this period.</p>
      </EmptyState>
    )
  return (
    <div className="overflow-x-auto border-t">
      <table className="w-full min-w-[860px] text-left">
        <thead className="text-[13px] text-muted-foreground">
          <tr className="border-b">
            <th className="py-2 pl-5 font-medium">Telephone</th>
            <th className="px-3 py-2 font-medium">Category</th>
            <th className="px-3 py-2 text-right font-medium">Conversations</th>
            <th className="px-3 py-2 text-right font-medium">In weeks</th>
            <th className="px-3 py-2 text-right font-medium">Confirmed</th>
            <th className="px-3 py-2 text-right font-medium">Not confirmed</th>
            <th className="py-2 pr-5 pl-3 text-right font-medium">First to last</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.telephone_code + row.category} className="border-b align-top last:border-0">
              <td className="py-2.5 pl-5">
                <span className="font-mono">{row.telephone_code}</span>
                <span className="block text-[13px] text-muted-foreground">{row.prison}</span>
              </td>
              <td className="px-3 py-2.5">
                <Link
                  to={`/transcripts?telephone=${encodeURIComponent(row.telephone_code)}&category=${row.category}`}
                  className="text-primary hover:underline"
                >
                  {CATEGORY_LABEL[row.category]}
                </Link>
              </td>
              {[row.conversations, row.weeks, row.confirmed, row.not_confirmed].map((value, i) => (
                <td key={i} className="px-3 py-2.5 text-right tabular-nums">
                  {value}
                </td>
              ))}
              <td className="py-2.5 pr-5 pl-3 text-right text-[13px] text-muted-foreground tabular-nums">
                {formatDateTime(row.first)}
                <span className="block">{formatDateTime(row.last)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
