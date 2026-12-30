import { useMutation } from '@tanstack/react-query'
import { ArrowUpRight, Check, RotateCcw } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { useCan, useUser } from '@/features/auth/use-auth'
import { api, errorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { VERDICT_LABEL } from '@/lib/labels'
import type { AlertDetail, AlertStep } from '@/lib/types'
import { useSave } from '@/lib/use-save'
import { cn } from '@/lib/utils'
import type { AlertDialog } from './step-modals'

/** Where the review stands, who holds it, and the steps this officer may take now. */
export function ReviewSteps({
  alert,
  onOpen,
}: {
  alert: AlertDetail
  onOpen: (dialog: AlertDialog) => void
}) {
  const user = useUser()
  const can = useCan()
  const save = useSave()
  const key = ['alert', alert.code]
  const direct = useMutation({ mutationFn: (step: () => Promise<AlertDetail>) => save(step(), key) })
  const may = (step: AlertStep) => alert.allowed_steps.includes(step)
  const { status, verdict, assigned_officer: officer, acknowledged } = alert
  const resolved = alert.actions.findLast((item) => item.action === 'resolved')
  const escalated = alert.actions.findLast((item) => item.action === 'escalated')
  const finding = alert.officer_findings.find((item) => item.is_current)

  return (
    <Card>
      <CardHeader title="Review" description={can('alerts.review') ? advice(alert, user.id, can('alerts.assign')) : 'Only officers take these steps. You can read along.'} />
      <div className="px-5 pb-5">
        {status === 'escalated' && escalated && (
          <div className="mb-4 rounded-md bg-high-soft px-3 py-2.5">
            <p className="font-medium">Escalated by {escalated.actor}</p>
            <p className="mt-0.5 break-words">{escalated.note}</p>
            <p className="mt-0.5 text-[13px] text-muted-foreground">
              {formatDateTime(escalated.created_at)}
            </p>
          </div>
        )}
        <ol className="space-y-4">
          <Step
            done={Boolean(acknowledged)}
            title="Acknowledged"
            detail={acknowledged && `${acknowledged.by}, ${formatDateTime(acknowledged.at)}`}
          >
            {may('acknowledge') && (
              <Button
                size="sm"
                disabled={direct.isPending}
                onClick={() => direct.mutate(() => api.acknowledgeAlert(alert.code))}
              >
                Acknowledge
              </Button>
            )}
          </Step>
          <Step
            done={Boolean(verdict)}
            title="Officer finding"
            detail={verdict && `${VERDICT_LABEL[verdict]}${finding ? `, ${finding.officer}` : ''}`}
          >
            {may('review') && (
              <Button
                size="sm"
                variant={verdict ? 'outline' : 'default'}
                onClick={() => onOpen('finding')}
              >
                {verdict ? 'Change finding' : 'Record finding'}
              </Button>
            )}
          </Step>
          <Step
            done={status === 'resolved'}
            title="Resolved"
            detail={
              status === 'resolved' &&
              resolved &&
              `${resolved.actor}, ${formatDateTime(resolved.created_at)}`
            }
            note={status === 'resolved' ? resolved?.note : undefined}
          >
            {may('resolve') &&
              (verdict ? (
                <Button size="sm" onClick={() => onOpen('resolve')}>
                  Resolve
                </Button>
              ) : (
                <p className="text-[13px] text-muted-foreground">Needs an officer finding first</p>
              ))}
          </Step>
        </ol>

        <div className="mt-5 border-t pt-4">
          <h3 className="font-medium">Assigned officer</h3>
          <p className="mt-0.5">
            {officer ? (
              <>
                {officer.full_name}
                <span className="text-muted-foreground">, {officer.role_label}</span>
              </>
            ) : (
              <span className="text-muted-foreground">Nobody yet</span>
            )}
          </p>
          {may('assign') && (
            <div className="mt-2.5 flex flex-wrap gap-2">
              {can('alerts.respond') && officer?.id !== user.id && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={direct.isPending}
                  onClick={() => direct.mutate(() => api.assignAlert(alert.code, user.id))}
                >
                  Assign to me
                </Button>
              )}
              {can('alerts.assign') && (
                <Button size="sm" variant="outline" onClick={() => onOpen('assign')}>
                  {officer ? 'Change officer' : 'Assign an officer'}
                </Button>
              )}
            </div>
          )}
        </div>

        {(may('escalate') || may('reopen')) && (
          <div className="mt-4 border-t pt-4">
            {may('escalate') ? (
              <Button size="sm" variant="outline" onClick={() => onOpen('escalate')}>
                <ArrowUpRight /> Escalate
              </Button>
            ) : (
              <Button size="sm" variant="outline" onClick={() => onOpen('reopen')}>
                <RotateCcw /> Reopen
              </Button>
            )}
          </div>
        )}
        {direct.error && (
          <p role="alert" className="mt-3 text-destructive">
            {errorMessage(direct.error)}
          </p>
        )}
      </div>
    </Card>
  )
}

function advice(alert: AlertDetail, userId: number, isSenior: boolean): string {
  const { status, assigned_officer: officer } = alert
  if (status === 'resolved') return 'This review is closed'
  if (isSenior && status !== 'escalated')
    return officer
      ? `${officer.full_name} is reviewing this. You decide once it is escalated`
      : 'Assign it to a monitoring officer, who does the review'
  if (officer && officer.id !== userId && !isSenior)
    return `${officer.full_name} is handling this. You can still add remarks${status === 'escalated' ? '' : ' or escalate'}`
  if (status === 'pending') return 'Acknowledge it to show that you are looking at it'
  if (status === 'escalated' && !isSenior) return 'The superintendent has to resolve this'
  return alert.verdict ? 'Ready to resolve' : 'Listen to the evidence, then record your finding'
}

function Step({
  done,
  title,
  detail,
  note,
  children,
}: {
  done: boolean
  title: string
  detail?: ReactNode
  note?: string | null
  children?: ReactNode
}) {
  return (
    <li className="flex gap-3">
      <span
        aria-hidden
        className={cn(
          'mt-px grid size-5 shrink-0 place-items-center rounded-full border',
          done ? 'border-ok bg-ok text-white' : 'border-input',
        )}
      >
        {done && <Check className="size-3.5" />}
      </span>
      <div className="min-w-0 flex-1">
        <p className={cn('font-medium', !done && 'text-muted-foreground')}>
          {title}
          <span className="sr-only">{done ? ', done' : ', not done'}</span>
        </p>
        {detail && <p className="text-[13px] text-muted-foreground">{detail}</p>}
        {note && <p className="mt-1 break-words whitespace-pre-line">{note}</p>}
        {children && <div className="mt-2 empty:hidden">{children}</div>}
      </div>
    </li>
  )
}
