import { useQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useNavigate } from 'react-router'
import { IncidentStatusLabel } from '@/components/badges'
import { ErrorState } from '@/components/feedback'
import { FormModal } from '@/components/form-modal'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { AlertPicker, type PickedAlert } from '@/features/alerts/alert-picker'
import { OfficerPicker } from '@/features/alerts/officer-picker'
import { api } from '@/lib/api'
import type { AlertRow, IncidentDetail } from '@/lib/types'
import { useSave } from '@/lib/use-save'

/** Opens an incident from one or more alerts and shows it. */
export function CreateIncidentModal({
  from,
  suggestedTitle = '',
  onClose,
}: {
  from?: PickedAlert
  suggestedTitle?: string
  onClose: () => void
}) {
  const [title, setTitle] = useState(suggestedTitle)
  const [description, setDescription] = useState('')
  const [alerts, setAlerts] = useState<PickedAlert[]>(from ? [from] : [])
  const save = useSave()
  const navigate = useNavigate()
  const id = useId()
  return (
    <FormModal
      title="Create an incident"
      description="Groups related alerts so they can be investigated and closed together."
      submitLabel="Create incident"
      ready={title.trim().length >= 3 && alerts.length > 0}
      onSubmit={async () => {
        const incident = await save(
          api.createIncident({
            title: title.trim(),
            description: description.trim(),
            alert_codes: alerts.map((alert) => alert.code),
          }),
        )
        navigate(`/incidents/${incident.code}`)
      }}
      onClose={onClose}
    >
      <div>
        <label htmlFor={`${id}-title`} className="font-medium">
          Title
        </label>
        <Input
          id={`${id}-title`}
          value={title}
          maxLength={200}
          onChange={(event) => setTitle(event.target.value)}
          className="mt-1.5"
        />
      </div>
      <div>
        <label htmlFor={`${id}-description`} className="font-medium">
          What connects these alerts <span className="font-normal">(optional)</span>
        </label>
        <Textarea
          id={`${id}-description`}
          value={description}
          maxLength={4000}
          onChange={(event) => setDescription(event.target.value)}
          className="mt-1.5 min-h-18"
        />
      </div>
      <AlertPicker selected={alerts} onChange={setAlerts} />
    </FormModal>
  )
}

/** Adds one alert to an incident that is still being worked on. */
export function AddToIncidentModal({ alert, onClose }: { alert: AlertRow; onClose: () => void }) {
  const save = useSave()
  const [chosen, setChosen] = useState<string>()
  const query = { page_size: 100 }
  const { data, error, refetch } = useQuery({
    queryKey: ['incidents', query],
    queryFn: () => api.incidents(query),
  })
  const open = data?.items.filter(
    (item) => item.status !== 'resolved' && !item.closure_requested_at && item.is_demo === alert.is_demo,
  )
  return (
    <FormModal
      title={`Add ${alert.code} to an incident`}
      description="Shows incidents that are open or in progress."
      submitLabel="Add to incident"
      ready={Boolean(chosen)}
      onSubmit={() => save(api.linkAlerts(chosen!, [alert.code]))}
      onClose={onClose}
    >
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !open ? (
        <Skeleton className="h-32" />
      ) : open.length === 0 ? (
        <p className="rounded-md border px-3 py-6 text-center text-muted-foreground">
          No incident is open. Create one instead.
        </p>
      ) : (
        <ul className="max-h-72 divide-y overflow-y-auto rounded-md border">
          {open.map((item) => (
            <li key={item.code}>
              <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5 hover:bg-accent has-checked:bg-accent">
                <input
                  type="radio"
                  name="incident"
                  className="size-4 accent-primary"
                  checked={chosen === item.code}
                  onChange={() => setChosen(item.code)}
                />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{item.title}</span>
                  <span className="block font-mono text-[13px] text-muted-foreground">
                    {item.code}
                  </span>
                </span>
                <IncidentStatusLabel status={item.status} />
              </label>
            </li>
          ))}
        </ul>
      )}
    </FormModal>
  )
}

export type IncidentDialog =
  | 'link'
  | 'officers'
  | 'request_closure'
  | 'return'
  | 'resolve'
  | 'reopen'
  | { unlink: string }

/** The window for one step on an incident. */
export function IncidentStepModal({
  incident,
  step,
  onClose,
}: {
  incident: IncidentDetail
  step: IncidentDialog
  onClose: () => void
}) {
  const save = useSave()
  const [alerts, setAlerts] = useState<PickedAlert[]>([])
  const [officers, setOfficers] = useState(incident.officers.map((officer) => officer.id))
  const { code } = incident
  const key = ['incident', code]

  if (step === 'link')
    return (
      <FormModal
        title="Link more alerts"
        description="An alert can belong to one incident at a time."
        submitLabel="Link alerts"
        ready={alerts.length > 0}
        onSubmit={() => save(api.linkAlerts(code, alerts.map((alert) => alert.code)), key)}
        onClose={onClose}
      >
        <AlertPicker selected={alerts} onChange={setAlerts} isDemo={incident.is_demo} />
      </FormModal>
    )
  if (step === 'officers')
    return (
      <FormModal
        title="Responsible officers"
        description="They investigate this incident and ask for its closure."
        submitLabel="Save officers"
        ready={officers.length > 0}
        onSubmit={() => save(api.setIncidentOfficers(code, officers), key)}
        onClose={onClose}
      >
        <OfficerPicker multiple selected={officers} onChange={setOfficers} />
      </FormModal>
    )
  if (step === 'request_closure')
    return (
      <FormModal
        title="Ask to close this incident"
        description="The superintendent reads your result and decides. Nothing can be linked or changed until then."
        note="Result of the investigation"
        submitLabel="Request closure"
        onSubmit={(note) => save(api.requestClosure(code, note), key)}
        onClose={onClose}
      />
    )
  if (step === 'return')
    return (
      <FormModal
        title="Ask for further investigation"
        description="The incident goes back to its officers and stays in progress."
        note="What is still missing"
        submitLabel="Send back"
        onSubmit={(reason) => save(api.returnIncident(code, reason), key)}
        onClose={onClose}
      />
    )
  if (step === 'resolve')
    return (
      <FormModal
        title="Approve the closure"
        description="The incident is closed. You can reopen it later."
        note="Reason for approving"
        submitLabel="Approve and close"
        onSubmit={(note) => save(api.resolveIncident(code, note), key)}
        onClose={onClose}
      />
    )
  if (step === 'reopen')
    return (
      <FormModal
        title="Reopen this incident"
        description="It returns to in progress. The earlier resolution stays in the history."
        note="Why it needs another look"
        submitLabel="Reopen incident"
        onSubmit={(reason) => save(api.reopenIncident(code, reason), key)}
        onClose={onClose}
      />
    )
  return (
    <FormModal
      title={`Unlink ${step.unlink}`}
      description="The alert itself is kept. Only its connection to this incident ends."
      note="Why it does not belong here"
      submitLabel="Unlink alert"
      onSubmit={(reason) => save(api.unlinkAlert(code, step.unlink, reason), key)}
      onClose={onClose}
    />
  )
}
