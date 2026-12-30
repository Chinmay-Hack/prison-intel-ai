import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleCheck, LoaderCircle, Monitor, RefreshCw, Smartphone } from 'lucide-react'
import { useState } from 'react'
import { ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { QrCode } from '@/features/live/qr-code'
import type { LiveSession } from '@/features/live/use-live-session'
import { api, errorMessage } from '@/lib/api'
import { formatDuration } from '@/lib/format'
import { PHONE_STATE_LABEL } from '@/lib/labels'
import type { Joining } from '@/lib/types'
import { cn } from '@/lib/utils'

const SIDES = [
  { side: 'prison', title: 'PRISONER SIDE', scan: 'Scan with prison-side phone' },
  { side: 'visitor', title: 'VISITOR SIDE', scan: "Scan with visitor's phone" },
] as const
type JoinSide = (typeof SIDES)[number]['side']

/** One QR code for each side, as long as a place is free or a phone is gone. */
export function JoinPanel({ session }: { session: LiveSession }) {
  const { code, phones } = session
  const client = useQueryClient()
  // The states are part of the key, so a QR code that was just used disappears at once.
  const key = ['joining', code, phones.map((phone) => phone.state).join()]
  const { data, error, refetch } = useQuery({
    queryKey: key,
    queryFn: () => api.joining(code),
    refetchInterval: 5000,
    placeholderData: (previous) => previous,
    gcTime: 0,
  })
  const reopen = useMutation({
    mutationFn: (side: JoinSide) => api.reopenPlace(code, side),
    onSuccess: (fresh) => client.setQueryData(key, fresh),
  })
  const [network, setNetwork] = useState(0)
  if (!data)
    return error ? (
      <Card>
        <ErrorState error={error} onRetry={() => refetch()} />
      </Card>
    ) : (
      <Skeleton className="h-[30rem]" />
    )
  const chosen = network % Math.max(1, data.pages.length)
  return (
    <Card className="p-5">
      {data.pages.length === 0 && (
        <p role="alert" className="mb-4 text-destructive">
          This computer is not on a network, so no phone can reach it. Connect it to Wi-Fi or switch
          on its mobile hotspot.
        </p>
      )}
      <div className="grid gap-5 sm:grid-cols-2">
        {SIDES.map(({ side, title, scan }) => (
          <Place
            key={side}
            title={title}
            scan={scan}
            place={data[side]}
            rows={data[side].qr[chosen]}
            link={side === 'prison' ? data.prison_link : null}
            busy={reopen.isPending}
            onReopen={() => reopen.mutate(side)}
          />
        ))}
      </div>
      {reopen.error && (
        <p role="alert" className="mt-3 text-destructive">
          {errorMessage(reopen.error)}
        </p>
      )}
      <div className="mt-5 space-y-1 border-t pt-3 text-[13px] text-muted-foreground">
        <p>
          Each QR code lets one phone into this call, so show it only to the person it is for. Phones
          must be on the same network as this computer. The first time, the browser warns about the
          certificate, because this computer made it itself. Choose Advanced, then continue.
        </p>
        {data.pages.length > 1 && (
          <p>
            The QR codes use {new URL(data.pages[chosen]).hostname}. If a phone cannot open the page,{' '}
            <button
              type="button"
              className="text-primary underline-offset-2 hover:underline"
              onClick={() => setNetwork(chosen + 1)}
            >
              use the other network address
            </button>
            .
          </p>
        )}
      </div>
    </Card>
  )
}

function Place({
  title,
  scan,
  place: { state, seconds_left: left },
  rows,
  link,
  busy,
  onReopen,
}: {
  title: string
  scan: string
  place: Joining['visitor']
  rows?: string[]
  link: string | null
  busy: boolean
  onReopen: () => void
}) {
  const joined = state === 'connected'
  return (
    <section
      aria-label={title}
      className="flex min-w-0 flex-col items-center gap-3 rounded-lg border p-5 text-center"
    >
      <h2 className="text-[17px] font-semibold tracking-wide">{title}</h2>
      {left !== null && rows ? (
        <>
          <QrCode rows={rows} label={`QR code, ${title.toLowerCase()}`} />
          <p className="text-[15px] font-medium">{scan}</p>
        </>
      ) : (
        <div className="flex aspect-square w-full max-w-80 flex-col items-center justify-center gap-3 rounded-md bg-muted">
          {joined ? (
            <CircleCheck aria-hidden className="size-16 text-ok" />
          ) : (
            <Smartphone aria-hidden className="size-14 text-muted-foreground" />
          )}
          {state === 'expired' && (
            <Button disabled={busy} onClick={onReopen}>
              <RefreshCw /> New QR code
            </Button>
          )}
        </div>
      )}
      <p
        role="status"
        className={cn(
          'flex items-center gap-1.5 text-[15px]',
          joined ? 'font-semibold text-ok' : 'text-muted-foreground',
        )}
      >
        {state === 'waiting' && (
          <LoaderCircle aria-hidden className="size-4 animate-spin motion-reduce:animate-none" />
        )}
        {PHONE_STATE_LABEL[state]}
      </p>
      {left !== null && (
        <p className="text-[13px] text-muted-foreground">QR code valid for {formatDuration(left)}</p>
      )}
      {link && (
        <Button asChild variant="ghost" size="sm">
          <a href={link} target="_blank" rel="noreferrer">
            <Monitor /> Use this computer instead of a phone
          </a>
        </Button>
      )}
      {left === null && state !== 'expired' && (
        <Replace busy={busy} onReplace={onReopen} />
      )}
    </section>
  )
}

/** Asks first: this puts a phone that has joined out of the call. */
function Replace({ busy, onReplace }: { busy: boolean; onReplace: () => void }) {
  const [asked, setAsked] = useState(false)
  if (!asked)
    return (
      <Button variant="ghost" size="sm" onClick={() => setAsked(true)}>
        Wrong phone?
      </Button>
    )
  return (
    <div role="group" aria-label="Remove this phone" className="space-y-2 text-[13px]">
      <p>This phone leaves the call, and a new QR code is shown for another one.</p>
      <div className="flex justify-center gap-2">
        <Button variant="outline" size="sm" disabled={busy} onClick={onReplace}>
          Remove this phone
        </Button>
        <Button variant="ghost" size="sm" onClick={() => setAsked(false)}>
          Keep it
        </Button>
      </div>
    </div>
  )
}
