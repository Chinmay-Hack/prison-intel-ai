import { useQuery } from '@tanstack/react-query'
import { Pencil, Plus } from 'lucide-react'
import { useState } from 'react'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Check, Field } from '@/components/field'
import { FormModal } from '@/components/form-modal'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { api } from '@/lib/api'
import { list, plural } from '@/lib/format'
import type { Facility } from '@/lib/types'
import { useSave } from '@/lib/use-save'

export function FacilitiesCard() {
  const manages = useCan()('telephones.manage')
  const [editing, setEditing] = useState<Facility | 'new'>()
  const { data, error, refetch } = useQuery({ queryKey: ['facilities'], queryFn: api.facilities })
  return (
    <Card>
      <CardHeader
        title="Facilities"
        description="The prisons these telephones belong to"
        action={
          manages && (
            <Button variant="outline" onClick={() => setEditing('new')}>
              <Plus /> Add facility
            </Button>
          )
        }
      />
      {error && !data ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !data ? (
        <Skeleton className="mx-5 mb-5 h-16" />
      ) : data.length === 0 ? (
        <EmptyState>
          <p>No facility is registered yet.</p>
        </EmptyState>
      ) : (
        <ul className="divide-y border-t">
          {data.map((facility) => (
            <li key={facility.code} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3">
              <span className="font-mono text-[13px]">{facility.code}</span>
              <span className="font-medium">{facility.name}</span>
              <span className="grow text-[13px] text-muted-foreground">
                {list(
                  facility.place,
                  plural(facility.telephones, 'telephone'),
                  plural(facility.active_calls, 'call') + ' now',
                )}
              </span>
              {manages && (
                <Button
                  size="sm"
                  variant="outline"
                  aria-label={`Edit facility ${facility.name}`}
                  onClick={() => setEditing(facility)}
                >
                  <Pencil /> Edit
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {editing && (
        <FacilityModal
          facility={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(undefined)}
        />
      )}
    </Card>
  )
}

function FacilityModal({ facility, onClose }: { facility?: Facility; onClose: () => void }) {
  const save = useSave()
  const [name, setName] = useState(facility?.name ?? '')
  const [place, setPlace] = useState(facility?.place ?? '')
  const [demo, setDemo] = useState(true)
  const changed = name.trim() !== facility?.name || place.trim() !== facility?.place
  return (
    <FormModal
      title={facility ? `Edit ${facility.name}` : 'Add a facility'}
      description="Telephones, calls and alerts can be filtered by facility."
      submitLabel={facility ? 'Save changes' : 'Add facility'}
      ready={Boolean(name.trim()) && changed}
      onClose={onClose}
      onSubmit={() =>
        save(
          facility
            ? api.changeFacility(facility.code, { name: name.trim(), place: place.trim() })
            : api.addFacility({ name: name.trim(), place: place.trim(), is_demo: demo }),
        )
      }
    >
      <Field label="Facility name">
        {(id) => (
          <Input id={id} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />
        )}
      </Field>
      <Field label="Town or district">
        {(id) => (
          <Input id={id} maxLength={160} value={place} onChange={(event) => setPlace(event.target.value)} />
        )}
      </Field>
      {!facility && (
        <Check checked={demo} onChange={setDemo} label="This is a fictional demonstration facility" />
      )}
    </FormModal>
  )
}
