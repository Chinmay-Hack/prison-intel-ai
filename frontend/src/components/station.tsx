import { Phone } from 'lucide-react'
import { Link } from 'react-router'
import { useCan } from '@/features/auth/use-auth'
import type { TelephoneRef } from '@/lib/types'
import { cn } from '@/lib/utils'

/** The station a call came from. Says so plainly when none was recorded. */
export function Station({
  telephone,
  session,
  className,
}: {
  telephone: TelephoneRef | null
  /** Adds the session ID behind it. */
  session?: string | null
  className?: string
}) {
  const can = useCan()
  if (!telephone)
    return (
      <span className={cn('text-[13px] text-muted-foreground', className)}>
        No telephone recorded
      </span>
    )
  const style = 'inline-flex items-center gap-1 font-mono font-medium whitespace-nowrap'
  return (
    <span className={cn('text-[13px]', className)}>
      {can('transcripts.view') ? (
        <Link
          to={`/telephones/${telephone.code}`}
          onClick={(event) => event.stopPropagation()}
          className={cn(style, 'text-primary hover:underline')}
        >
          <Phone aria-hidden className="size-3" /> {telephone.code}
        </Link>
      ) : (
        <span className={style}>{telephone.code}</span>
      )}{' '}
      <span className="text-muted-foreground">
        {telephone.block}
        {session && <span className="font-mono">, {session}</span>}
      </span>
    </span>
  )
}
