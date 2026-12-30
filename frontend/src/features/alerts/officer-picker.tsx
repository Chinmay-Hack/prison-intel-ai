import { useQuery } from '@tanstack/react-query'
import { ErrorState } from '@/components/feedback'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { plural } from '@/lib/format'

/** Officers who can review alerts, with what they already have open. */
export function OfficerPicker({
  selected,
  onChange,
  multiple = false,
}: {
  selected: number[]
  onChange: (ids: number[]) => void
  multiple?: boolean
}) {
  const { data, error, refetch } = useQuery({ queryKey: ['officers'], queryFn: api.officers })
  if (error) return <ErrorState error={error} onRetry={() => refetch()} />
  if (!data) return <Skeleton className="h-48" />
  return (
    <fieldset>
      <legend className="font-medium">{multiple ? 'Responsible officers' : 'Officer'}</legend>
      <ul className="mt-1.5 max-h-72 divide-y overflow-y-auto rounded-md border">
        {data.filter((officer) => officer.can_be_assigned || selected.includes(officer.id)).map((officer) => (
          <li key={officer.id}>
            <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5 hover:bg-accent has-checked:bg-accent">
              <input
                type={multiple ? 'checkbox' : 'radio'}
                name="officer"
                className="size-4 accent-primary"
                checked={selected.includes(officer.id)}
                onChange={(event) =>
                  onChange(
                    !multiple
                      ? [officer.id]
                      : event.target.checked
                        ? [...selected, officer.id]
                        : selected.filter((id) => id !== officer.id),
                  )
                }
              />
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{officer.full_name}</span>
                <span className="block text-[13px] text-muted-foreground">
                  {officer.role_label}
                </span>
              </span>
              <span className="text-right text-[13px] text-muted-foreground">
                {plural(officer.open_alerts, 'open alert')}
              </span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  )
}
