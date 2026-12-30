import { useQuery } from '@tanstack/react-query'
import { Check, Minus, Plus } from 'lucide-react'
import { useState } from 'react'
import { ErrorState } from '@/components/feedback'
import { SearchBox } from '@/components/search-box'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useUser } from '@/features/auth/use-auth'
import { PageTitle } from '@/features/dashboard/figures'
import { AccountModal, ActiveModal, SetPasswordModal } from '@/features/users/account-modals'
import { api } from '@/lib/api'
import { formatDateTime, plural } from '@/lib/format'
import { PERMISSION_LABEL } from '@/lib/labels'
import type { Account, Permission, Role } from '@/lib/types'

type Dialog = { kind: 'new' } | { kind: 'edit' | 'password' | 'active'; account: Account }

export default function UsersPage() {
  const me = useUser()
  const [dialog, setDialog] = useState<Dialog>()
  const [q, setQ] = useState('')
  const accounts = useQuery({ queryKey: ['users'], queryFn: api.accounts })
  const roles = useQuery({ queryKey: ['roles'], queryFn: api.roles })
  const facilities = useQuery({ queryKey: ['facilities'], queryFn: api.facilities })
  const names = new Map(facilities.data?.map((item) => [item.code, item.name]))
  const close = () => setDialog(undefined)
  const shown = accounts.data?.filter((item) =>
    [item.full_name, item.username, item.role_label].some((text) => text.toLowerCase().includes(q.trim().toLowerCase())),
  )
  const failed = accounts.error ?? roles.error
  return (
    <div className="space-y-5">
      <PageTitle
        title="User Accounts"
        action={
          <Button disabled={!roles.data} onClick={() => setDialog({ kind: 'new' })}>
            <Plus /> Create account
          </Button>
        }
      >
        Who may use the system, in which role and for which facilities. Every change is in the audit trail.
      </PageTitle>
      {failed && !accounts.data ? (
        <Card>
          <ErrorState error={failed} onRetry={() => { accounts.refetch(); roles.refetch() }} />
        </Card>
      ) : (
        <Card>
          <CardHeader
            title="Accounts"
            description={accounts.data ? plural(accounts.data.length, 'account') : 'Loading'}
            action={<SearchBox value={q} onChange={setQ} label="Search accounts" placeholder="Search name or role" />}
          />
          {!shown ? (
            <Skeleton className="mx-5 mb-5 h-72" />
          ) : (
            <div className="overflow-x-auto border-t">
              <table className="w-full min-w-[980px] text-left">
                <thead className="text-[13px] text-muted-foreground">
                  <tr className="border-b">
                    {['Person', 'Role', 'Facilities', 'Status', 'Last sign-in', ''].map((name) => (
                      <th key={name} className="px-3 py-2 font-medium first:pl-5 last:pr-5">
                        {name || <span className="sr-only">Actions</span>}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.map((item) => (
                    <tr key={item.id} className="border-b align-top last:border-0">
                      <td className="py-3 pr-3 pl-5">
                        <span className="font-medium">{item.full_name}</span>
                        <span className="block font-mono text-[13px] text-muted-foreground">{item.username}</span>
                      </td>
                      <td className="px-3 py-3">
                        {item.role_label}
                        <span className="block text-[13px] text-muted-foreground">{item.designation}</span>
                      </td>
                      <td className="max-w-60 px-3 py-3">
                        {item.all_facilities || item.role === 'administrator'
                          ? 'All facilities'
                          : item.facility_codes.map((code) => names.get(code) ?? code).join(', ') || 'None'}
                      </td>
                      <td className="px-3 py-3">
                        {item.is_active ? (item.is_locked ? 'Locked after wrong passwords' : 'Active') : 'Switched off'}
                        {item.must_change_password && (
                          <span className="block text-[13px] text-muted-foreground">Must choose a password</span>
                        )}
                      </td>
                      <td className="px-3 py-3 text-[13px] text-muted-foreground">
                        {item.last_login_at ? formatDateTime(item.last_login_at) : 'Never'}
                      </td>
                      <td className="py-3 pr-5 pl-3">
                        {item.id === me.id ? (
                          <p className="text-right text-[13px] text-muted-foreground">
                            Your own account. Another administrator can change it.
                          </p>
                        ) : (
                          <div className="flex justify-end gap-1.5">
                            <Button size="sm" variant="outline" disabled={!roles.data} aria-label={`Edit ${item.full_name}`} onClick={() => setDialog({ kind: 'edit', account: item })}>
                              Edit
                            </Button>
                            <Button size="sm" variant="outline" aria-label={`Set a password for ${item.full_name}`} onClick={() => setDialog({ kind: 'password', account: item })}>
                              Password
                            </Button>
                            <Button size="sm" variant="outline" aria-label={`Switch ${item.is_active ? 'off' : 'on'} ${item.full_name}`} onClick={() => setDialog({ kind: 'active', account: item })}>
                              {item.is_active ? 'Switch off' : 'Switch on'}
                            </Button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
      {roles.data && <RoleMatrix roles={roles.data} />}
      {dialog?.kind === 'new' && <AccountModal roles={roles.data!} onClose={close} />}
      {dialog?.kind === 'edit' && <AccountModal account={dialog.account} roles={roles.data!} onClose={close} />}
      {dialog?.kind === 'password' && <SetPasswordModal account={dialog.account} onClose={close} />}
      {dialog?.kind === 'active' && <ActiveModal account={dialog.account} onClose={close} />}
    </div>
  )
}

/** Read from the server, so it always shows the rules that are enforced. */
function RoleMatrix({ roles }: { roles: Role[] }) {
  return (
    <Card>
      <CardHeader title="What each role may do" description="These rules are enforced by the server" />
      <div className="overflow-x-auto border-t">
        <table className="w-full min-w-[760px] text-left">
          <thead className="text-[13px]">
            <tr className="border-b">
              <th className="py-2 pl-5 font-medium text-muted-foreground">Permission</th>
              {roles.map((role) => (
                <th key={role.name} className="px-3 py-2 text-center font-medium">
                  {role.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(Object.keys(PERMISSION_LABEL) as Permission[]).map((permission) => (
              <tr key={permission} className="border-b last:border-0">
                <th scope="row" className="py-2 pl-5 font-normal">
                  {PERMISSION_LABEL[permission]}
                </th>
                {roles.map((role) => {
                  const has = role.permissions.includes(permission)
                  const Icon = has ? Check : Minus
                  return (
                    <td key={role.name} className="px-3 py-2">
                      <Icon aria-hidden className={`mx-auto size-4 ${has ? 'text-ok' : 'text-muted-foreground/50'}`} />
                      <span className="sr-only">{has ? 'Yes' : 'No'}</span>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
