import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { PlaceFilter } from '@/features/telephones/place-filter'
import type { PlaceFilters } from '@/lib/api'
import { today } from '@/lib/format'
import { CATEGORY_LABEL, PRIORITY_LABEL } from '@/lib/labels'
import { CATEGORIES, type Category, PRIORITIES, type Priority } from '@/lib/types'
import { cn } from '@/lib/utils'
import {
  type DashboardParams,
  RANGE_PRESETS,
  type RangePreset,
  type UpdateParams,
} from './use-dashboard-params'

const RANGE_LABEL: Record<RangePreset, string> = {
  '7': '7 days',
  '30': '30 days',
  '90': '90 days',
  custom: 'Custom',
}
const CATEGORY_OPTIONS = [
  { value: 'all' as const, label: 'All categories' },
  ...CATEGORIES.map((value) => ({ value, label: CATEGORY_LABEL[value] })),
]
const PRIORITY_OPTIONS = [
  { value: 'all' as const, label: 'All priorities' },
  ...PRIORITIES.map((value) => ({ value, label: PRIORITY_LABEL[value] })),
]

export function FilterBar({
  params,
  place,
  update,
}: {
  params: DashboardParams
  place: PlaceFilters
  update: UpdateParams
}) {
  const { range, start, end, category, priority } = params

  function chooseRange(next: RangePreset) {
    // Custom starts from the dates already on screen.
    if (next === 'custom') update({ range: next, start, end })
    else update({ range: next === '30' ? undefined : next, start: undefined, end: undefined })
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div role="group" aria-label="Date range" className="flex rounded-md border border-input bg-card p-0.5">
        {RANGE_PRESETS.map((preset) => (
          <button
            key={preset}
            type="button"
            aria-pressed={range === preset}
            onClick={() => chooseRange(preset)}
            className={cn(
              'h-7.5 rounded-[5px] px-3 text-muted-foreground transition-colors hover:text-foreground',
              range === preset && 'bg-navy-800 font-medium text-white hover:text-white',
            )}
          >
            {RANGE_LABEL[preset]}
          </button>
        ))}
      </div>
      {range === 'custom' && (
        <div className="flex items-center gap-2">
          <Input
            type="date"
            aria-label="Start date"
            value={start}
            max={end}
            onChange={(event) => event.target.value && update({ start: event.target.value })}
            className="w-38"
          />
          <span className="text-muted-foreground">to</span>
          <Input
            type="date"
            aria-label="End date"
            value={end}
            min={start}
            max={today()}
            onChange={(event) => event.target.value && update({ end: event.target.value })}
            className="w-38"
          />
        </div>
      )}
      <Select<Category | 'all'>
        label="Category"
        value={category ?? 'all'}
        options={CATEGORY_OPTIONS}
        onValueChange={(value) => update({ category: value === 'all' ? undefined : value })}
        className="w-52"
      />
      <Select<Priority | 'all'>
        label="Priority"
        value={priority ?? 'all'}
        options={PRIORITY_OPTIONS}
        onValueChange={(value) => update({ priority: value === 'all' ? undefined : value })}
        className="w-36"
      />
      <PlaceFilter value={place} update={update} />
      {(category || priority || params.telephone || params.area || range !== '30') && (
        <Button
          variant="ghost"
          onClick={() =>
            update({
              range: undefined,
              start: undefined,
              end: undefined,
              category: undefined,
              priority: undefined,
              telephone: undefined,
              area: undefined,
            })
          }
          className="text-muted-foreground"
        >
          <X /> Clear filters
        </Button>
      )}
    </div>
  )
}
