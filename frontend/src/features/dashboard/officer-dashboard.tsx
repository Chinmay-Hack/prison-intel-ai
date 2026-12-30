import { useQuery } from '@tanstack/react-query'
import { PhoneCall } from 'lucide-react'
import { Link, useNavigate } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Station } from '@/components/station'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { ActivityCard } from '@/features/dashboard/activity-card'
import { CallMonitor } from '@/features/live/call-monitor'
import { api } from '@/lib/api'
import { Figures, PageTitle } from './figures'
import { AlertList, IncidentList } from './work-lists'

/** The officer's own shift: calls in progress, new alerts and assigned work. */
export function OfficerDashboard() {
  const navigate = useNavigate()
  const { data, error, refetch } = useQuery({
    queryKey: ['role-dashboard', 'officer'],
    queryFn: api.officerDashboard,
    refetchInterval: 5000,
  })
  return (
    <div className="space-y-5">
      <PageTitle
        title="My Work"
        action={
          <Button asChild>
            <Link to="/live">
              <PhoneCall /> Live Monitoring
            </Link>
          </Button>
        }
      >
        Calls in progress, new alerts and what is assigned to you.
      </PageTitle>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : (
        <Figures
          label="Your work"
          items={
            data && [
              { label: 'To acknowledge', value: data.to_acknowledge, to: '/alerts?assigned=me&status=pending', urgent: true },
              { label: 'In your review', value: data.in_review, to: '/alerts?assigned=me&status=acknowledged' },
              { label: 'You escalated', value: data.escalated, to: '/alerts?assigned=me&status=escalated' },
              { label: 'New, without an officer', value: data.unassigned, to: '/alerts?assigned=nobody&status=pending' },
              {
                label: 'Your open incidents',
                value: data.open_incidents,
                hint: data.awaiting_approval > 0 && `${data.awaiting_approval} waiting for approval`,
                to: '/incidents',
              },
              { label: 'Findings to answer', value: data.open_findings, to: '/findings?open=1' },
              { label: 'Calls started today', value: data.calls_today },
              { label: 'Alerts resolved today', value: data.reviewed_today },
            ]
          }
        />
      )}
      <ActiveCalls />
      <div className="grid items-start gap-5 xl:grid-cols-2">
        <div className="min-w-0 space-y-5">
          <AlertList
            title="Assigned to you"
            description="Acknowledge first, then listen and record your finding"
            to="/alerts?assigned=me"
            empty="No alert waits for your acknowledgement."
            query={{ assigned: 'me', status: 'pending' }}
          />
          <IncidentList
            title="Your incidents"
            description="Investigations you are part of"
            to="/incidents"
            empty="You have no incident."
            query={{ sort: 'updated' }}
          />
        </div>
        <div className="min-w-0 space-y-5">
          <AlertList
            title="Incoming alerts"
            description="Nobody has taken these yet"
            to="/alerts?assigned=nobody&status=pending"
            empty="Every alert has an officer."
            query={{ assigned: 'nobody', status: 'pending' }}
          />
          <ActivityCard mine onOpenAlert={(code) => navigate(`/alerts/${code}`)} />
        </div>
      </div>
    </div>
  )
}

const SHOWN = 2

function ActiveCalls() {
  const { data, error, refetch } = useQuery({
    queryKey: ['live-sessions'],
    queryFn: api.liveSessions,
    refetchInterval: 5000,
  })
  return (
    <Card>
      <CardHeader
        title="Active calls"
        description="The conversation appears here while people talk"
        action={
          (data?.active.length ?? 0) > SHOWN && (
            <Link to="/live" className="text-[13px] text-primary hover:underline">
              Show all {data!.active.length}
            </Link>
          )
        }
      />
      {error && !data ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !data ? (
        <Skeleton className="mx-5 mb-5 h-24" />
      ) : data.active.length === 0 ? (
        <EmptyState className="py-8">
          <p>No call is in progress. Start one under Live Monitoring.</p>
        </EmptyState>
      ) : (
        <ul className="grid gap-px border-t bg-border lg:grid-cols-2">
          {data.active.slice(0, SHOWN).map((call) => (
            <li key={call.code} className="min-w-0 space-y-3 bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Station telephone={call.telephone} session={call.code} />
                <Button asChild size="sm" variant="outline">
                  <Link to={`/live/${call.code}`}>Open the call</Link>
                </Button>
              </div>
              {call.state === 'waiting' ? (
                <p className="text-muted-foreground">Waiting for the two phones to join.</p>
              ) : (
                <CallMonitor code={call.code} />
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
