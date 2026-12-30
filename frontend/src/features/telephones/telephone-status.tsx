import { useMutation } from '@tanstack/react-query'
import { CircleCheck, PhoneCall, PhoneOff, Plug, Unplug } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useCan } from '@/features/auth/use-auth'
import { api, errorMessage } from '@/lib/api'
import { TELEPHONE_STATUS_LABEL } from '@/lib/labels'
import type { Telephone, TelephoneStatus } from '@/lib/types'
import { useSave } from '@/lib/use-save'
import { cn } from '@/lib/utils'

const ICON = {
  in_call: PhoneCall,
  idle: CircleCheck,
  disconnected: Unplug,
  inactive: PhoneOff,
} satisfies Record<TelephoneStatus, unknown>

export function TelephoneStatusLabel({ status }: { status: TelephoneStatus }) {
  const Icon = ICON[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 text-[13px] whitespace-nowrap',
        status === 'in_call' && 'font-medium text-primary',
        status === 'inactive' && 'text-muted-foreground',
      )}
    >
      <Icon
        aria-hidden
        className={cn(
          'size-3.5',
          status === 'idle' && 'text-ok',
          status === 'disconnected' && 'text-high',
        )}
      />
      {TELEPHONE_STATUS_LABEL[status]}
    </span>
  )
}

/** Connect or disconnect the simulated audio feed. */
export function FeedButton({ telephone }: { telephone: Telephone }) {
  const save = useSave()
  const can = useCan()
  const { code, feed_connected: connected, is_active: active } = telephone
  const change = useMutation({ mutationFn: () => save(api.setTelephoneFeed(code, !connected)) })
  if (!can('monitoring.manage') || !active) return null
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        aria-label={`${connected ? 'Disconnect' : 'Connect'} the feed of ${code}`}
        disabled={change.isPending}
        onClick={() => change.mutate()}
      >
        {connected ? <Unplug /> : <Plug />} {connected ? 'Disconnect' : 'Connect feed'}
      </Button>
      {change.error && (
        <p role="alert" className="w-full text-[13px] text-destructive">
          {errorMessage(change.error)}
        </p>
      )}
    </>
  )
}

export function ActiveButton({ telephone }: { telephone: Telephone }) {
  const save = useSave()
  const can = useCan()
  const { code, is_active: active } = telephone
  const change = useMutation({ mutationFn: () => save(api.setTelephoneActive(code, !active)) })
  if (!can('telephones.manage')) return null
  return (
    <>
      <Button
        size="sm"
        variant="outline"
        aria-label={`${active ? 'Deactivate' : 'Activate'} ${code}`}
        disabled={change.isPending}
        onClick={() => change.mutate()}
      >
        {active ? 'Deactivate' : 'Activate'}
      </Button>
      {change.error && (
        <p role="alert" className="w-full text-[13px] text-destructive">
          {errorMessage(change.error)}
        </p>
      )}
    </>
  )
}
