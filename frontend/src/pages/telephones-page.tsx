import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Pencil, Plus, RefreshCw } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { SearchBox } from '@/components/search-box'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { AccessNumber } from '@/features/telephones/access-number'
import { FacilitiesCard } from '@/features/telephones/facilities-card'
import { Counts } from '@/features/telephones/counts'
import { PlaceFilter } from '@/features/telephones/place-filter'
import { placeFrom } from '@/features/telephones/places'
import { AddTelephonesModal, EditTelephoneModal, NewNumberModal } from '@/features/telephones/telephone-modals'
import {
  ActiveButton,
  FeedButton,
  TelephoneStatusLabel,
} from '@/features/telephones/telephone-status'
import { api } from '@/lib/api'
import { formatRelative, list, plural } from '@/lib/format'
import { TELEPHONE_STATUS_LABEL } from '@/lib/labels'
import { type Telephone, TELEPHONE_STATUSES } from '@/lib/types'
import { oneOf, useUrlParams } from '@/lib/url-params'

const STATUS_OPTIONS = [
  { value: 'all', label: 'Any status' },
  ...TELEPHONE_STATUSES.map((value) => ({ value, label: TELEPHONE_STATUS_LABEL[value] })),
] as const

export default function TelephonesPage() {
  const [search, update] = useUrlParams()
  const can = useCan()
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<Telephone>()
  const [renewing, setRenewing] = useState<Telephone>()
  const query = {
    ...placeFrom(search),
    telephone: undefined,
    q: search.get('q') || undefined,
    status: oneOf(search.get('status'), TELEPHONE_STATUSES),
  }
  const { data, error, refetch } = useQuery({
    queryKey: ['telephones', query],
    queryFn: () => api.telephones(query),
    placeholderData: keepPreviousData,
    refetchInterval: 5000,
  })
  const find = useCallback((q: string) => update({ q }), [update])
  const manages = can('telephones.manage')

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-[22px] font-semibold tracking-tight">Telephones</h1>
          <p className="text-muted-foreground">
            The telephone stations of each facility. No real prison line is connected.
          </p>
        </div>
        {manages && (
          <Button onClick={() => setAdding(true)}>
            <Plus /> Add telephones
          </Button>
        )}
      </div>
      <Counts counts={data?.counts} />
      <Card>
        <CardHeader
          title="All stations"
          description={data ? `${plural(data.items.length, 'telephone')} found` : 'Loading'}
          action={
            <div className="flex flex-wrap gap-2">
              <SearchBox
                value={query.q ?? ''}
                onChange={find}
                label="Search telephones"
                placeholder="Search ID, name or location"
              />
              <PlaceFilter value={query} update={update} only="area" />
              <Select
                label="Status"
                value={query.status ?? 'all'}
                options={STATUS_OPTIONS}
                onValueChange={(status) => update({ status: status === 'all' ? undefined : status })}
                className="w-44"
              />
            </div>
          }
        />
        {error && !data ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : !data ? (
          <Skeleton className="mx-5 mb-5 h-64" />
        ) : data.items.length === 0 ? (
          <EmptyState>
            <p>{data.counts.total ? 'No telephone matches.' : 'No telephone is registered yet.'}</p>
          </EmptyState>
        ) : (
          <div className="overflow-x-auto border-t">
            <table className="w-full min-w-[1080px] text-left">
              <thead className="text-[13px] text-muted-foreground">
                <tr className="border-b">
                  <th className="py-2 pl-5 font-medium">Telephone</th>
                  <th className="py-2 font-medium">Block and location</th>
                  <th className="py-2 font-medium">Status</th>
                  <th className="py-2 font-medium">Monitoring</th>
                  {data.items.some((phone) => phone.access_number) && (
                    <th className="py-2 font-medium">Access number</th>
                  )}
                  <th className="py-2 text-right font-medium">Calls</th>
                  <th className="py-2 pr-6 text-right font-medium">Alerts</th>
                  <th className="py-2 font-medium">Last call</th>
                  <th className="py-2 pr-5">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((phone) => (
                  <Row
                    key={phone.code}
                    phone={phone}
                    onEdit={() => setEditing(phone)}
                    onRenew={() => setRenewing(phone)}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <FacilitiesCard />
      {adding && (
        <AddTelephonesModal prison={data?.areas[0]?.prison} onClose={() => setAdding(false)} />
      )}
      {editing && <EditTelephoneModal telephone={editing} onClose={() => setEditing(undefined)} />}
      {renewing && <NewNumberModal telephone={renewing} onClose={() => setRenewing(undefined)} />}
    </div>
  )
}

function Row({
  phone,
  onEdit,
  onRenew,
}: {
  phone: Telephone
  onEdit: () => void
  onRenew: () => void
}) {
  const can = useCan()
  return (
    <tr className="border-b align-top last:border-0">
      <td className="py-3 pr-4 pl-5">
        <p className="flex items-center gap-2">
          {can('transcripts.view') ? (
            <Link
              to={`/telephones/${phone.code}`}
              className="font-mono font-medium whitespace-nowrap text-primary hover:underline"
            >
              {phone.code}
            </Link>
          ) : (
            <span className="font-mono font-medium">{phone.code}</span>
          )}
        </p>
        <p className="text-[13px] text-muted-foreground">{phone.name}</p>
      </td>
      <td className="py-3 pr-4">
        {phone.block}
        <p className="text-[13px] text-muted-foreground">{list(phone.location, phone.prison)}</p>
      </td>
      <td className="py-3 pr-4">
        <TelephoneStatusLabel status={phone.status} />
        {phone.call && can('live.view') && (
          <p>
            <Link
              to={`/live/${phone.call.code}`}
              className="font-mono text-[13px] text-primary hover:underline"
            >
              {phone.call.code}
            </Link>
          </p>
        )}
      </td>
      <td className="py-3 pr-4 text-[13px]">
        {phone.monitoring_authorized ? 'Authorized' : 'Not authorized'}
        <p className="text-muted-foreground">{phone.authorization_reference}</p>
      </td>
      {phone.access_number && (
        <td className="py-3 pr-4 whitespace-nowrap">
          <AccessNumber number={phone.access_number} telephone={phone.code} />
        </td>
      )}
      <td className="py-3 text-right tabular-nums">{phone.call_count}</td>
      <td className="py-3 pr-6 text-right tabular-nums">
        {phone.alert_count}
        {phone.pending_alerts > 0 && (
          <p className="text-[13px] whitespace-nowrap text-muted-foreground">{phone.pending_alerts} pending</p>
        )}
      </td>
      <td className="py-3 pr-4 text-[13px] whitespace-nowrap text-muted-foreground">
        {phone.last_activity_at ? formatRelative(phone.last_activity_at) : 'None yet'}
      </td>
      <td className="py-3 pr-5">
        <div className="ml-auto flex max-w-72 flex-wrap justify-end gap-1.5">
          {can('telephones.manage') && (
            <Button size="sm" variant="outline" aria-label={`Edit ${phone.code}`} onClick={onEdit}>
              <Pencil /> Edit
            </Button>
          )}
          {can('telephones.manage') && (
            <Button size="sm" variant="outline" aria-label={`New access number for ${phone.code}`} onClick={onRenew}>
              <RefreshCw /> New number
            </Button>
          )}
          <FeedButton telephone={phone} />
          <ActiveButton telephone={phone} />
        </div>
      </td>
    </tr>
  )
}
