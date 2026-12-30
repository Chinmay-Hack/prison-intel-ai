import { BrainCircuit, UserCheck } from 'lucide-react'
import type { ReactNode } from 'react'
import { VerdictLabel } from '@/components/badges'
import { Card } from '@/components/ui/card'
import { Provenance } from '@/features/alerts/provenance'
import { Signs } from '@/features/alerts/signs'
import { formatDateTime } from '@/lib/format'
import { AI_DISCLAIMER, engineLabel } from '@/lib/labels'
import type { AlertDetail, Verdict } from '@/lib/types'
import { cn } from '@/lib/utils'

function Header({ icon, title, tag, by }: { icon: ReactNode; title: string; tag: string; by: string }) {
  return (
    <header className="flex flex-wrap items-start gap-x-3 gap-y-1 px-5 pt-4 pb-3">
      <span aria-hidden className="mt-0.5 [&_svg]:size-4.5">
        {icon}
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="text-[15px] font-semibold">{title}</h2>
        <p className="text-[13px] text-muted-foreground">{by}</p>
      </div>
      <span className="rounded-sm border px-1.5 text-[11px] leading-5 font-semibold tracking-wide">
        {tag}
      </span>
    </header>
  )
}

/** What the software noticed. Dashed, so it never looks like a confirmed fact. */
export function ObservationCard({ alert }: { alert: AlertDetail }) {
  return (
    <Card className="border-dashed border-navy-300 bg-transparent shadow-none">
      <Header
        icon={<BrainCircuit />}
        title={alert.provenance.is_ai ? 'AI Observation' : 'Automatic observation'}
        by={engineLabel(alert.analysis_engine)}
        tag="NOT VERIFIED"
      />
      <div className="space-y-3 px-5 pb-5">
        <p>{alert.reasoning}</p>
        <Signs signs={alert.signs} />
        {alert.uncertainties.length > 0 && (
          <div>
            <h3 className="font-medium">What is uncertain</h3>
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted-foreground marker:text-navy-300">
              {alert.uncertainties.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}
        {alert.recommended_review && (
          <div>
            <h3 className="font-medium">Suggested review</h3>
            <p className="mt-1">{alert.recommended_review}</p>
          </div>
        )}
        <p className="text-[13px] text-muted-foreground">
          {AI_DISCLAIMER}
        </p>
        <Provenance origin={alert.provenance} verified={alert.verdict !== null} />
      </div>
    </Card>
  )
}

const TAG: Record<Verdict, string> = {
  confirmed: 'OFFICER VERIFIED',
  not_confirmed: 'NOT SUBSTANTIATED',
  unclear: 'STILL REQUIRES REVIEW',
}

/** What officers concluded after listening. */
export function OfficerFindingsCard({ alert, action }: { alert: AlertDetail; action?: ReactNode }) {
  const findings = alert.officer_findings.toReversed()
  const current = findings.find((finding) => finding.is_current)
  return (
    <Card>
      <Header
        icon={<UserCheck />}
        title="Officer finding"
        by={current ? `${current.officer}, ${current.officer_role}` : 'Recorded by a person after listening'}
        tag={current ? TAG[current.verdict] : 'NOT RECORDED YET'}
      />
      <div className="px-5 pb-5">
        {findings.length === 0 && (
          <p className="text-muted-foreground">
            {alert.status === 'resolved'
              ? 'This alert was closed before findings were recorded separately. See the remarks and history.'
              : 'No officer has recorded a conclusion about this passage.'}
          </p>
        )}
        <ul className="space-y-4">
          {findings.map((finding) => (
            <li key={finding.id} className={cn(!finding.is_current && 'text-muted-foreground')}>
              <p className="flex flex-wrap items-center gap-x-3">
                <VerdictLabel
                  verdict={finding.verdict}
                  className={finding.is_current ? 'text-base font-semibold' : 'font-medium'}
                />
                {!finding.is_current && <span className="text-[13px]">No longer current</span>}
              </p>
              <p className="mt-1 break-words whitespace-pre-line">{finding.note}</p>
              <p className="mt-1 text-[13px] text-muted-foreground">
                {finding.officer}, {formatDateTime(finding.created_at)}
              </p>
            </li>
          ))}
        </ul>
        {action && <div className="mt-4">{action}</div>}
      </div>
    </Card>
  )
}
