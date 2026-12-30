import { LoaderCircle, Lock } from 'lucide-react'
import { Navigate, Outlet, useLocation } from 'react-router'
import { EmptyState, ErrorState } from '@/components/feedback'
import { Card } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import type { Permission, User } from '@/lib/types'
import { PasswordCard } from './password-card'
import { useCan, useLogout, useMe } from './use-auth'

export function RequireAuth() {
  const { data: user, error, isPending, refetch } = useMe()
  const location = useLocation()

  if (isPending)
    return (
      <div role="status" className="grid min-h-dvh place-items-center text-muted-foreground">
        <span className="flex items-center gap-2">
          <LoaderCircle className="size-4 animate-spin" /> Checking your session
        </span>
      </div>
    )
  if (error)
    return <ErrorState error={error} onRetry={() => refetch()} className="min-h-dvh content-center" />
  if (!user)
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (user.must_change_password) return <FirstPassword user={user} />
  return <Outlet />
}

/** An administrator chose the current password, so the server allows nothing else yet. */
function FirstPassword({ user }: { user: User }) {
  const logout = useLogout()
  return (
    <main className="mx-auto max-w-2xl space-y-5 px-4 py-10">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">Choose your own password</h1>
        <p className="text-muted-foreground">
          An administrator set the password you just used. Change it before you continue, so that only
          you know it.
        </p>
      </div>
      <PasswordCard user={user} />
      <Button variant="outline" onClick={() => logout.mutate()}>
        Sign out
      </Button>
    </main>
  )
}

export function RequirePermission({ permission }: { permission: Permission }) {
  const can = useCan()
  if (can(permission)) return <Outlet />
  return (
    <Card>
      <EmptyState>
        <Lock aria-hidden className="size-5" />
        <p className="max-w-sm">
          Your role does not have access to this screen. Ask an administrator if you need it.
        </p>
      </EmptyState>
    </Card>
  )
}
