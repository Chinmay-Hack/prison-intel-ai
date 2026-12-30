import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Plus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { IncidentStatusLabel, PriorityBadge, ReviewStatusLabel, StatusLabel } from '@/components/badges'
import { ErrorState } from '@/components/feedback'
import { RemarksCard } from '@/components/remarks-card'
import { Station } from '@/components/station'
import { Timeline } from '@/components/timeline'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { AssessmentHistory, EarlierCallsCard } from '@/features/alerts/assessments'
import { EvidenceCard } from '@/features/alerts/evidence-card'
import { ObservationCard, OfficerFindingsCard } from '@/features/alerts/findings'
import { ReviewSteps } from '@/features/alerts/review-steps'
import { type AlertDialog, AlertStepModal } from '@/features/alerts/step-modals'
import { useMarkRead, usePageVisible } from '@/features/alerts/use-notices'
import { useCan } from '@/features/auth/use-auth'
import { AddToIncidentModal, CreateIncidentModal } from '@/features/incidents/incident-modals'
import { api } from '@/lib/api'
import { formatDateTime, list } from '@/lib/format'
import { ACTION_VERB, CATEGORY_LABEL } from '@/lib/labels'
import type { AlertDetail } from '@/lib/types'
import { useSave } from '@/lib/use-save'

/** Everything needed to review one alert: listen, read, conclude, act. */
export default function AlertPage() {
  const { code = '' } = useParams()
  const { data, error, refetch } = useQuery({
    queryKey: ['alert', code],
    queryFn: () => api.alert(code),
  })
  const reviews = useCan()('alerts.review')
  const visible = usePageVisible()
  const { mutate: markRead } = useMarkRead()
  const opened = data?.code
  useEffect(() => {
    if (opened && reviews && visible) markRead({ codes: [opened] })
  }, [opened, reviews, visible, markRead])
  return (
    <div className="space-y-5">
      <Button asChild variant="ghost" size="sm" className="-ml-3">
        <Link to="/alerts">
          <ArrowLeft /> Alert Center
        </Link>
      </Button>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : data ? (
        <Review key={data.code} alert={data} />
      ) : (
        <Skeleton className="h-[32rem]" />
      )}
    </div>
  )
}

function Review({ alert }: { alert: AlertDetail }) {
  const save = useSave()
  const can = useCan()
  const [dialog, setDialog] = useState<AlertDialog | 'create-incident' | 'add-to-incident'>()
  const close = () => setDialog(undefined)
  return (
    <>
      <header>
        <h1 className="text-[22px] font-semibold tracking-tight">
          {CATEGORY_LABEL[alert.category]}
        </h1>
        <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="font-mono text-[13px] text-muted-foreground">{alert.code}</span>
          <PriorityBadge priority={alert.priority} />
          <StatusLabel status={alert.status} />
          {alert.review_status && <ReviewStatusLabel status={alert.review_status} />}
          <span className="text-[13px] text-muted-foreground">
            Raised {formatDateTime(alert.created_at)}
          </span>
          <Station telephone={alert.telephone} session={alert.session_code} />
        </p>
      </header>

      <div className="grid items-start gap-5 xl:grid-cols-[1fr_380px]">
        <div className="min-w-0 space-y-5">
          <EvidenceCard alert={alert} />
          <div className="grid items-start gap-5 lg:grid-cols-2">
            <ObservationCard alert={alert} />
            <OfficerFindingsCard alert={alert} />
          </div>
          <AssessmentHistory alert={alert} />
          {can('transcripts.view') && <EarlierCallsCard alert={alert} />}
          <RemarksCard
            remarks={alert.remarks}
            onAdd={
              alert.allowed_steps.includes('remark')
                ? (body) => save(api.remarkOnAlert(alert.code, body), ['alert', alert.code])
                : undefined
            }
          />
        </div>
        <div className="min-w-0 space-y-5">
          <ReviewSteps alert={alert} onOpen={setDialog} />
          {can('findings.submit') && (
            <Button asChild variant="outline" className="w-full">
              <Link to={`/findings?alert=${alert.code}`}>Report a finding about this alert</Link>
            </Button>
          )}
          <Card>
            <CardHeader title="Incident" />
            <div className="px-5 pb-5">
              {alert.incident ? (
                <>
                  <Link
                    to={`/incidents/${alert.incident.code}`}
                    className="font-medium text-primary hover:underline"
                  >
                    {alert.incident.title}
                  </Link>
                  <p className="mt-1 flex flex-wrap items-center gap-x-3">
                    <span className="font-mono text-[13px] text-muted-foreground">
                      {alert.incident.code}
                    </span>
                    <IncidentStatusLabel status={alert.incident.status} />
                  </p>
                </>
              ) : (
                <>
                  <p className="text-muted-foreground">Not part of an incident.</p>
                  {can('alerts.respond') && <div className="mt-2.5 flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => setDialog('create-incident')}>
                      <Plus /> Create incident
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => setDialog('add-to-incident')}>
                      Add to existing
                    </Button>
                  </div>}
                </>
              )}
            </div>
          </Card>
          <Card>
            <CardHeader title="History" description="Every step, with who and when" />
            <div className="px-5 pb-5 pl-6">
              <Timeline
                items={alert.actions.map((item) => ({
                  id: item.id,
                  actor: item.actor ?? 'System',
                  text: `${ACTION_VERB[item.action]} this alert`,
                  note: item.note,
                  at: item.created_at,
                }))}
              />
            </div>
          </Card>
        </div>
      </div>

      {dialog === 'create-incident' ? (
        <CreateIncidentModal
          from={alert}
          suggestedTitle={list(CATEGORY_LABEL[alert.category], alert.telephone?.code, alert.location)}
          onClose={close}
        />
      ) : dialog === 'add-to-incident' ? (
        <AddToIncidentModal alert={alert} onClose={close} />
      ) : (
        dialog && <AlertStepModal alert={alert} step={dialog} onClose={close} />
      )}
    </>
  )
}
