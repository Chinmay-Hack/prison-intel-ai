import { ArrowRight, BellRing, Volume2, VolumeX, X } from 'lucide-react'
import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Link, useLocation } from 'react-router'
import { PriorityBadge } from '@/components/badges'
import { Button } from '@/components/ui/button'
import { list, plural } from '@/lib/format'
import { CATEGORY_LABEL } from '@/lib/labels'
import type { Notices } from '@/lib/types'
import { alertSound } from './alert-sound'
import { useNotices } from './use-notices'

const AT_ONCE = 3

/** How many pending alerts this user has not seen yet, for the link to the Alert Center. */
export function UnreadCount() {
  const unread = useNotices().data?.unread
  if (!unread) return null
  return (
    <span className="ml-auto rounded-full bg-critical px-1.5 text-xs leading-5 font-semibold text-white tabular-nums">
      {unread > 99 ? '99+' : unread}
      <span className="sr-only"> unread</span>
    </span>
  )
}

export function AlertSoundButton() {
  const on = useSyncExternalStore(alertSound.subscribe, alertSound.isOn)
  const Icon = on ? Volume2 : VolumeX
  return (
    <Button
      variant="ghost"
      size="icon"
      aria-pressed={on}
      aria-label="Alert sound"
      title={on ? 'Alert sound is on' : 'Alert sound is off'}
      onClick={() => alertSound.set(!on)}
    >
      <Icon />
    </Button>
  )
}

/** Alerts that came in, or became more urgent, since the page was opened. */
function useArrivals(data: Notices | undefined) {
  const known = useRef<Map<string, string>>(null)
  const [open, setOpen] = useState<string[]>([])

  useEffect(() => {
    if (!data) return
    const before = known.current
    known.current = new Map([
      ...(before ?? []),
      ...data.urgent.map(({ code, priority }) => [code, priority] as const),
    ])
    // What was already waiting when the page opened is in the counter, not in a pop-up.
    if (!before) return
    const arrived = data.urgent.filter(({ code, priority }) => {
      const was = before.get(code)
      return !was || (was === 'high' && priority === 'critical')
    })
    if (!arrived.length) return
    setOpen((codes) => [...new Set([...arrived.map(({ code }) => code), ...codes])])
    alertSound.play(arrived.some(({ priority }) => priority === 'critical'))
  }, [data])

  const close = (codes: string[]) => setOpen((all) => all.filter((code) => !codes.includes(code)))
  // An alert that somebody has taken care of is no longer in the list, so its pop-up goes too.
  return { arrivals: (data?.urgent ?? []).filter(({ code }) => open.includes(code)), close }
}

/** Pop-ups for high and critical alerts, on whatever page the officer is. They stay until closed. */
export function NewAlerts() {
  const { arrivals, close } = useArrivals(useNotices().data)
  const { pathname } = useLocation()
  const shown = arrivals.filter(({ code }) => pathname !== `/alerts/${code}`)
  const more = shown.length - AT_ONCE

  return (
    <section
      aria-label="New alerts"
      className="pointer-events-none fixed inset-x-4 bottom-4 z-40 space-y-2 sm:left-auto sm:w-96"
    >
      {shown.slice(0, AT_ONCE).map((alert) => (
        <div
          key={alert.code}
          role="alert"
          className="pointer-events-auto animate-fade-in rounded-lg border border-critical/40 bg-card p-4 shadow-pop"
        >
          <div className="flex items-start gap-3">
            <BellRing aria-hidden className="mt-0.5 size-5 shrink-0 text-critical" />
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{CATEGORY_LABEL[alert.category]}</p>
              <p className="text-[13px] text-muted-foreground">
                {list(alert.telephone?.code, alert.telephone?.block, alert.code)}
              </p>
              {alert.call_active && (
                <p className="text-[13px] font-medium text-primary">Call in progress</p>
              )}
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="-mt-2 -mr-2"
              aria-label={`Close the message about ${alert.code}`}
              onClick={() => close([alert.code])}
            >
              <X />
            </Button>
          </div>
          <div className="mt-3 flex items-center justify-between gap-3">
            <PriorityBadge priority={alert.priority} />
            <Button asChild size="sm">
              <Link to={`/alerts/${alert.code}`} onClick={() => close([alert.code])}>
                Review alert <ArrowRight />
              </Link>
            </Button>
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            An indication from the AI. An officer decides.
          </p>
        </div>
      ))}
      {more > 0 && (
        <Button asChild variant="outline" className="pointer-events-auto w-full bg-card shadow-pop">
          <Link to="/alerts?status=pending" onClick={() => close(shown.map(({ code }) => code))}>
            {plural(more, 'more new alert')}
          </Link>
        </Button>
      )}
    </section>
  )
}
