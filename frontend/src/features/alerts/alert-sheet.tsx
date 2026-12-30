import { useQuery } from '@tanstack/react-query'
import { AudioLines, ClipboardCheck, Info, Lock } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { PriorityBadge, StatusLabel, VerdictLabel } from '@/components/badges'
import { ErrorState } from '@/components/feedback'
import { Timeline } from '@/components/timeline'
import { Station } from '@/components/station'
import { Translation } from '@/components/translation'
import { Button } from '@/components/ui/button'
import { Sheet } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { useCan } from '@/features/auth/use-auth'
import { api } from '@/lib/api'
import { formatTimecode } from '@/lib/format'
import { ACTION_VERB, AI_DISCLAIMER, CATEGORY_LABEL, engineLabel, languageLabel } from '@/lib/labels'
import type { AlertDetail } from '@/lib/types'

/** Quick look at one alert without leaving the dashboard. */
export function AlertSheet({ code, onClose }: { code: string | undefined; onClose: () => void }) {
  const { data, error, refetch } = useQuery({
    queryKey: ['alert', code],
    queryFn: () => api.alert(code!),
    enabled: Boolean(code),
  })
  return (
    <Sheet open={Boolean(code)} onOpenChange={(open) => !open && onClose()} title={`Alert ${code ?? ''}`}>
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} className="mt-20" />
      ) : data ? (
        <Detail alert={data} />
      ) : (
        <div className="space-y-4 p-6 pt-16">
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-28" />
          <Skeleton className="h-40" />
        </div>
      )}
    </Sheet>
  )
}

function Detail({ alert }: { alert: AlertDetail }) {
  const can = useCan()
  return (
    <>
      <header className="border-b px-6 pt-4 pr-16 pb-4">
        <p className="flex items-center gap-2.5">
          <span className="font-mono text-[13px] font-medium text-muted-foreground">{alert.code}</span>
        </p>
        <h2 className="mt-1 text-xl font-semibold tracking-tight">{CATEGORY_LABEL[alert.category]}</h2>
        <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1">
          <PriorityBadge priority={alert.priority} />
          <StatusLabel status={alert.status} />
          <span className="text-[13px] text-muted-foreground">
            {alert.assigned_to ? `Assigned to ${alert.assigned_to}` : 'Unassigned'}
          </span>
        </p>
        {can('alerts.view') && (
          <Button asChild size="sm" className="mt-3">
            <Link to={`/alerts/${alert.code}`}>
              <ClipboardCheck /> {alert.status === 'resolved' || !can('alerts.review') ? 'Open the review' : 'Review this alert'}
            </Link>
          </Button>
        )}
      </header>

      <div className="flex-1 space-y-7 overflow-y-auto px-6 py-6">
        {alert.evidence_restricted ? (
          <p className="flex items-start gap-2.5 rounded-md bg-muted p-4">
            <Lock aria-hidden className="mt-0.5 size-4 shrink-0" />
            Your role can see alert statistics, but not conversation text or its analysis.
          </p>
        ) : (
          <>
            <Section title="Evidence">
              <blockquote className="rounded-md bg-muted p-4">
                <p lang={alert.language ?? undefined} className="text-base">
                  {alert.evidence}
                </p>
                {alert.evidence_translation && (
                  <p className="mt-2 text-muted-foreground">
                    <Translation>{alert.evidence_translation}</Translation>
                  </p>
                )}
                <footer className="mt-3 font-mono text-[13px] text-muted-foreground">
                  {formatTimecode(alert.start_seconds)} to {formatTimecode(alert.end_seconds)}
                </footer>
              </blockquote>
              <Button asChild variant="outline" size="sm" className="mt-3">
                <Link to={`/transcripts/${alert.recording_code}?focus=${alert.code}`}>
                  <AudioLines /> Open in the full conversation
                </Link>
              </Button>
            </Section>
            {alert.verdict && (
              <Section title="Officer finding">
                <VerdictLabel verdict={alert.verdict} className="font-medium" />
              </Section>
            )}
            <Section title="Why it was flagged">
              <p>{alert.reasoning}</p>
              <p className="mt-3 flex items-start gap-2 text-[13px] text-muted-foreground">
                <Info aria-hidden className="mt-0.5 size-3.5 shrink-0" />
                {AI_DISCLAIMER}
              </p>
            </Section>
            <Section title="What is uncertain">
              {alert.uncertainties.length ? (
                <ul className="list-disc space-y-1 pl-5 marker:text-navy-300">
                  {alert.uncertainties.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted-foreground">No uncertainties were listed.</p>
              )}
            </Section>
          </>
        )}

        <Section title="Recording">
          <dl className="grid grid-cols-[7rem_1fr] gap-y-1.5">
            <Fact label="ID">
              <span className="font-mono text-[13px]">{alert.recording_code}</span>
            </Fact>
            <Fact label="Title">{alert.recording_title}</Fact>
            <Fact label="Telephone">
              <Station telephone={alert.telephone} session={alert.session_code} />
            </Fact>
            <Fact label="Location">{alert.location}</Fact>
            <Fact label="Language">{languageLabel(alert.language)}</Fact>
            <Fact label="Analyzed by">{engineLabel(alert.analysis_engine)}</Fact>
          </dl>
        </Section>

        <Section title="History">
          <Timeline
            items={alert.actions.map((item) => ({
              id: item.id,
              actor: item.actor ?? 'System',
              text: `${ACTION_VERB[item.action]} this alert`,
              note: item.note,
              at: item.created_at,
            }))}
          />
        </Section>
      </div>
    </>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 font-semibold">{title}</h3>
      {children}
    </section>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd>{children}</dd>
    </>
  )
}
