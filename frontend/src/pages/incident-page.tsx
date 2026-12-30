import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowLeft, Check, Link2, RotateCcw, Unlink } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import {
  IncidentStatusLabel,
  PriorityBadge,
  StatusLabel,
  VerdictLabel,
} from '@/components/badges'
import { ErrorState } from '@/components/feedback'
import { RemarksCard } from '@/components/remarks-card'
import { Timeline } from '@/components/timeline'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { type IncidentDialog, IncidentStepModal } from '@/features/incidents/incident-modals'
import { api, errorMessage } from '@/lib/api'
import { formatDateTime, list, plural } from '@/lib/format'
import { CATEGORY_LABEL, INCIDENT_VERB } from '@/lib/labels'
import type { IncidentDetail, IncidentStep } from '@/lib/types'
import { useSave } from '@/lib/use-save'

export default function IncidentPage() {
  const { code = '' } = useParams()
  const { data, error, refetch } = useQuery({
    queryKey: ['incident', code],
    queryFn: () => api.incident(code),
  })
  return (
    <div className="space-y-5">
      <Button asChild variant="ghost" size="sm" className="-ml-3">
        <Link to="/incidents">
          <ArrowLeft /> All incidents
        </Link>
      </Button>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : data ? (
        <Case key={data.code} incident={data} />
      ) : (
        <Skeleton className="h-[32rem]" />
      )}
    </div>
  )
}

function Case({ incident }: { incident: IncidentDetail }) {
  const save = useSave()
  const [dialog, setDialog] = useState<IncidentDialog>()
  const key = ['incident', incident.code]
  const start = useMutation({ mutationFn: () => save(api.startIncident(incident.code), key) })
  const may = (step: IncidentStep) => incident.allowed_steps.includes(step)
  const request = incident.closure_requested_at
    ? incident.events.findLast((item) => item.event === 'closure_requested')
    : undefined
  const resolution = incident.events.findLast((item) => item.event === 'resolved')

  return (
    <>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[22px] font-semibold tracking-tight">{incident.title}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1">
            <span className="font-mono text-[13px] text-muted-foreground">{incident.code}</span>
            <PriorityBadge priority={incident.priority} />
            <IncidentStatusLabel status={incident.status} waiting={incident.closure_requested_at !== null} />
            <span className="text-[13px] text-muted-foreground">
              Opened by {incident.created_by}, {formatDateTime(incident.created_at)}
            </span>
          </p>
        </div>
        <div className="flex gap-2">
          {may('start') && (
            <Button disabled={start.isPending} onClick={() => start.mutate()}>
              Start work
            </Button>
          )}
          {may('request_closure') && (
            <Button
              disabled={incident.open_alerts > 0}
              title={incident.open_alerts ? 'Resolve every linked alert first' : undefined}
              onClick={() => setDialog('request_closure')}
            >
              <Check /> Request closure
            </Button>
          )}
          {may('return') && (
            <Button variant="outline" onClick={() => setDialog('return')}>
              <RotateCcw /> Ask for further investigation
            </Button>
          )}
          {may('resolve') && (
            <Button onClick={() => setDialog('resolve')}>
              <Check /> Approve closure
            </Button>
          )}
          {may('reopen') && (
            <Button variant="outline" onClick={() => setDialog('reopen')}>
              <RotateCcw /> Reopen
            </Button>
          )}
        </div>
      </header>
      {start.error && (
        <p role="alert" className="text-destructive">
          {errorMessage(start.error)}
        </p>
      )}

      <div className="grid items-start gap-5 xl:grid-cols-[1fr_380px]">
        <div className="min-w-0 space-y-5">
          {request && (
            <Card className="border-high/40 bg-high-soft px-5 py-4 shadow-none">
              <h2 className="text-[15px] font-semibold">
                {request.actor} asked to close this, {formatDateTime(request.created_at)}
              </h2>
              <p className="mt-1 break-words whitespace-pre-line">{request.note}</p>
              <p className="mt-1 text-[13px] text-muted-foreground">
                The superintendent approves the closure or asks for further investigation.
              </p>
            </Card>
          )}
          {incident.status === 'resolved' && resolution && (
            <Card className="border-ok/40 bg-ok-soft px-5 py-4 shadow-none">
              <h2 className="text-[15px] font-semibold">
                Closed by {resolution.actor}, {formatDateTime(resolution.created_at)}
              </h2>
              <p className="mt-1 break-words whitespace-pre-line">{resolution.note}</p>
            </Card>
          )}
          {incident.description && (
            <Card>
              <CardHeader title="What connects these alerts" />
              <p className="px-5 pb-5 break-words whitespace-pre-line">{incident.description}</p>
            </Card>
          )}
          <Card>
            <CardHeader
              title="Linked alerts"
              description={
                incident.open_alerts
                  ? `${incident.open_alerts} of ${plural(incident.alert_count, 'alert')} still open. All must be resolved before the incident can be closed.`
                  : `${plural(incident.alert_count, 'alert')}, all resolved`
              }
              action={
                may('link') && (
                  <Button size="sm" variant="outline" onClick={() => setDialog('link')}>
                    <Link2 /> Link alerts
                  </Button>
                )
              }
            />
            <ul className="divide-y border-t">
              {incident.alerts.map((alert) => (
                <li key={alert.code} className="flex items-start gap-3 px-5 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <Link
                        to={`/alerts/${alert.code}`}
                        className="font-mono text-[13px] font-medium text-primary hover:underline"
                      >
                        {alert.code}
                      </Link>
                      <span>{CATEGORY_LABEL[alert.category]}</span>
                      <PriorityBadge priority={alert.priority} />
                    </p>
                    <p
                      lang={alert.language ?? undefined}
                      className="mt-1 truncate text-muted-foreground"
                    >
                      {alert.evidence}
                    </p>
                    <p className="mt-1 flex flex-wrap items-center gap-x-4 text-[13px]">
                      <StatusLabel status={alert.status} />
                      {alert.verdict && <VerdictLabel verdict={alert.verdict} />}
                      <span className="text-muted-foreground">
                        {list(alert.assigned_to ?? 'Unassigned', alert.telephone?.code, alert.telephone?.block, alert.location)}
                      </span>
                    </p>
                  </div>
                  {may('unlink') && incident.alerts.length > 1 && (
                    <Button
                      size="icon"
                      variant="ghost"
                      aria-label={`Unlink ${alert.code}`}
                      title="Unlink"
                      onClick={() => setDialog({ unlink: alert.code })}
                    >
                      <Unlink />
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          </Card>
          <RemarksCard
            remarks={incident.events
              .filter((item) => item.event === 'remark_added')
              .map((item) => ({
                id: item.id,
                author: item.actor,
                author_role: item.actor_role,
                body: item.note ?? '',
                created_at: item.created_at,
              }))}
            onAdd={
              may('remark')
                ? (body) => save(api.remarkOnIncident(incident.code, body), key)
                : undefined
            }
          />
        </div>
        <div className="min-w-0 space-y-5">
          <Card>
            <CardHeader
              title="Responsible officers"
              action={
                may('assign') && (
                  <Button size="sm" variant="outline" onClick={() => setDialog('officers')}>
                    Change
                  </Button>
                )
              }
            />
            <ul className="space-y-2 px-5 pb-5">
              {incident.officers.map((officer) => (
                <li key={officer.id}>
                  {officer.full_name}
                  <span className="text-muted-foreground">, {officer.role_label}</span>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardHeader title="History" description="Every step, with who and when" />
            <div className="px-5 pb-5 pl-6">
              <Timeline
                items={incident.events.map((item) => ({
                  id: item.id,
                  actor: item.actor,
                  text: (
                    <>
                      {INCIDENT_VERB[item.event]} this incident
                      {item.alert_code && (
                        <span className="font-mono text-[13px]"> ({item.alert_code})</span>
                      )}
                    </>
                  ),
                  note: item.note,
                  at: item.created_at,
                }))}
              />
            </div>
          </Card>
        </div>
      </div>
      {dialog && (
        <IncidentStepModal incident={incident} step={dialog} onClose={() => setDialog(undefined)} />
      )}
    </>
  )
}
