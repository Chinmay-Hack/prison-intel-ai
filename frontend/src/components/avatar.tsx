import { api } from '@/lib/api'
import type { User } from '@/lib/types'
import { cn } from '@/lib/utils'

/** The signed-in officer's photo, or their initials. Decorative: the name is always beside it. */
export function Avatar({
  user,
  preview,
  className,
}: {
  user: User
  /** A picture that is not saved yet. */
  preview?: string
  className?: string
}) {
  const source = preview ?? (user.photo_changed_at ? api.photoUrl(user.photo_changed_at) : null)
  if (source)
    return <img src={source} alt="" className={cn('size-8 rounded-full object-cover', className)} />
  const initials = user.full_name
    .split(' ')
    .map((part) => part[0])
    .slice(0, 2)
    .join('')
  return (
    <span
      aria-hidden
      className={cn(
        'grid size-8 place-items-center rounded-full bg-navy-800 text-xs font-semibold text-white',
        className,
      )}
    >
      {initials}
    </span>
  )
}
