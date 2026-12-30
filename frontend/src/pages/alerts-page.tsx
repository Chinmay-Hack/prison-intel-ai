import { useNavigate } from 'react-router'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/select'
import { AlertTable } from '@/features/alerts/alert-table'
import { useMarkRead, useNotices } from '@/features/alerts/use-notices'
import { useCan } from '@/features/auth/use-auth'
import { PlaceFilter } from '@/features/telephones/place-filter'
import { placeFrom } from '@/features/telephones/places'
import { type AlertQuery, errorMessage } from '@/lib/api'
import { addDays, plural, today } from '@/lib/format'
import { AI_DISCLAIMER, CATEGORY_LABEL, PRIORITY_LABEL } from '@/lib/labels'
import { ALERT_STATUSES, CATEGORIES, PRIORITIES } from '@/lib/types'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'

const SORTS = ['newest', 'oldest', 'priority'] as const
const HOLDERS = [
  { value: 'all', label: 'Any officer' },
  { value: 'me', label: 'Assigned to me' },
  { value: 'nobody', label: 'Unassigned' },
] as const
const CALL_OPTIONS = [
  { value: 'all', label: 'All calls' },
  { value: 'active', label: 'Calls in progress' },
] as const
const PRIORITY_OPTIONS = [
  { value: 'all', label: 'Any priority' },
  ...PRIORITIES.map((value) => ({ value, label: PRIORITY_LABEL[value] })),
] as const
const CATEGORY_OPTIONS = [
  { value: 'all', label: 'Any category' },
  ...CATEGORIES.map((value) => ({ value, label: CATEGORY_LABEL[value] })),
] as const

export default function AlertsPage() {
  const [search, update] = useUrlParams()
  const navigate = useNavigate()
  const can = useCan()
  const holders = can('alerts.respond') ? HOLDERS : HOLDERS.filter((item) => item.value !== 'me')
  const assigned = oneOf(search.get('assigned'), ['me', 'nobody'])
  const priority = oneOf(search.get('priority'), PRIORITIES)
  const category = oneOf(search.get('category'), CATEGORIES)
  const query: AlertQuery & { page_size: number } = {
    start: addDays(today(), -364),
    end: today(),
    status: oneOf(search.get('status'), ALERT_STATUSES),
    sort: oneOf(search.get('sort'), SORTS) ?? 'newest',
    q: search.get('q') || undefined,
    page: pageFrom(search),
    page_size: 12,
    assigned,
    priority,
    category,
    ...placeFrom(search),
    active_call: search.get('call') === 'active' || undefined,
  }
  const chosen = (value: string) => (value === 'all' ? undefined : value)
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[22px] font-semibold tracking-tight">Alert Center</h1>
          <p className="text-muted-foreground">
            {can('alerts.respond')
              ? 'Listen to the evidence, record what you conclude and decide what happens next.'
              : can('alerts.assign')
                ? 'Assign alerts to monitoring officers and decide what they escalate.'
                : 'What was flagged and what officers concluded. Reading only for your role.'}
          </p>
          <p className="mt-1 text-[13px] text-muted-foreground">{AI_DISCLAIMER}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <PlaceFilter value={query} update={update} />
          <Select
            label="Calls"
            value={query.active_call ? 'active' : 'all'}
            options={CALL_OPTIONS}
            onValueChange={(value) => update({ call: chosen(value) })}
            className="w-44"
          />
          <Select
            label="Assigned officer"
            value={assigned ?? 'all'}
            options={holders}
            onValueChange={(value) => update({ assigned: chosen(value) })}
            className="w-40"
          />
          <Select
            label="Priority"
            value={priority ?? 'all'}
            options={PRIORITY_OPTIONS}
            onValueChange={(value) => update({ priority: chosen(value) })}
            className="w-34"
          />
          <Select
            label="Category"
            value={category ?? 'all'}
            options={CATEGORY_OPTIONS}
            onValueChange={(value) => update({ category: chosen(value) })}
            className="w-52"
          />
        </div>
      </div>
      {can('alerts.review') && <UnreadBar />}
      <AlertTable
        marksRead={can('alerts.review')}
        title="Alerts from the last 12 months"
        query={query}
        update={update}
        onOpen={(code) => navigate(`/alerts/${code}`)}
      />
    </div>
  )
}

/** What is left on other pages of the list. Reading is per user and is not a review. */
function UnreadBar() {
  const { data } = useNotices()
  const read = useMarkRead()
  if (!data?.unread || !data.newest) return null
  const until = data.newest
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border bg-card px-5 py-3">
      <p className="min-w-0 flex-1">
        <span className="font-medium">{plural(data.unread, 'unread alert')}.</span>{' '}
        <span className="text-muted-foreground">
          The alerts on each page you open count as read, for you only. They stay pending until an
          officer reviews them.
        </span>
      </p>
      {read.error && (
        <p role="alert" className="text-destructive">
          {errorMessage(read.error)}
        </p>
      )}
      <Button
        variant="outline"
        size="sm"
        disabled={read.isPending}
        onClick={() => read.mutate({ raised_until: until })}
      >
        Mark all as read
      </Button>
    </div>
  )
}
