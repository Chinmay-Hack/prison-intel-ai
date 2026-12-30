import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useState } from 'react'
import { PriorityBadge } from '@/components/badges'
import { ErrorState } from '@/components/feedback'
import { SearchBox } from '@/components/search-box'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { addDays, formatDateTime, list, today } from '@/lib/format'
import { CATEGORY_LABEL } from '@/lib/labels'
import type { AlertRow } from '@/lib/types'
import { cn } from '@/lib/utils'

export type PickedAlert = Pick<AlertRow, 'code' | 'is_demo'>

/** Chooses alerts that do not belong to an incident yet. */
export function AlertPicker({
  selected,
  onChange,
  isDemo,
}: {
  selected: PickedAlert[]
  onChange: (alerts: PickedAlert[]) => void
  /** Demo and real records cannot share an incident. Undefined until the first choice. */
  isDemo?: boolean
}) {
  const [q, setQ] = useState('')
  const query = {
    start: addDays(today(), -364),
    end: today(),
    q: q || undefined,
    in_incident: false,
    page_size: 20,
  }
  const { data, error, refetch } = useQuery({
    queryKey: ['alerts', query],
    queryFn: () => api.alerts(query),
    placeholderData: keepPreviousData,
  })
  const kind = isDemo ?? selected[0]?.is_demo
  return (
    <div role="group" aria-label="Alerts to link">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium">Alerts to link</p>
        <SearchBox
          value={q}
          onChange={setQ}
          label="Search alerts to link"
          placeholder="Search ID, text or location"
          className="w-60"
        />
      </div>
      {selected.length > 0 && (
        <ul aria-label="Chosen alerts" className="mt-2 flex flex-wrap gap-1.5">
          {selected.map((alert) => (
            <li
              key={alert.code}
              className="flex items-center gap-1 rounded-sm bg-secondary py-0.5 pr-1 pl-2 font-mono text-[13px]"
            >
              {alert.code}
              <button
                type="button"
                aria-label={`Remove ${alert.code}`}
                onClick={() => onChange(selected.filter((item) => item.code !== alert.code))}
                className="grid size-5 place-items-center rounded-sm hover:bg-accent"
              >
                <X className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-2 max-h-60 overflow-y-auto rounded-md border">
        {error ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : !data ? (
          <Skeleton className="h-40" />
        ) : data.items.length === 0 ? (
          <p className="px-3 py-6 text-center text-muted-foreground">No unlinked alerts found.</p>
        ) : (
          <ul className="divide-y">
            {data.items.map((alert) => {
              const checked = selected.some((item) => item.code === alert.code)
              const blocked = !checked && kind !== undefined && kind !== alert.is_demo
              return (
                <li key={alert.code}>
                  <label
                    title={blocked ? 'Demo and real records cannot share an incident' : undefined}
                    className={cn(
                      'flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-accent has-checked:bg-accent',
                      blocked && 'cursor-not-allowed opacity-50',
                    )}
                  >
                    <input
                      type="checkbox"
                      className="size-4 accent-primary"
                      disabled={blocked}
                      checked={checked}
                      onChange={() =>
                        onChange(
                          checked
                            ? selected.filter((item) => item.code !== alert.code)
                            : [...selected, { code: alert.code, is_demo: alert.is_demo }],
                        )
                      }
                    />
                    <span className="min-w-0 flex-1">
                      <span className="font-mono text-[13px] font-medium">{alert.code}</span>{' '}
                      {CATEGORY_LABEL[alert.category]}
                      <span className="block truncate text-[13px] text-muted-foreground">
                        {list(alert.location, formatDateTime(alert.created_at))}
                      </span>
                    </span>
                    <PriorityBadge priority={alert.priority} />
                  </label>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </div>
  )
}
