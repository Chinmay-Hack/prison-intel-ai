import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { HealthCard } from '@/features/dashboard/health-card'
import { Counts } from '@/features/telephones/counts'
import { FacilitiesCard } from '@/features/telephones/facilities-card'
import { api } from '@/lib/api'
import { actionLabel } from '@/lib/labels'
import { formatRelative, plural } from '@/lib/format'
import { Figures, PageTitle } from './figures'

/** The system itself: accounts, setup, services and security. No conversations. */
export function AdminDashboard() {
  const { data, error, refetch } = useQuery({
    queryKey: ['role-dashboard', 'admin'],
    queryFn: api.adminDashboard,
    refetchInterval: 15_000,
  })
  if (error && !data)
    return (
      <Card>
        <ErrorState error={error} onRetry={() => refetch()} />
      </Card>
    )
  const people = data?.roles.reduce((sum, role) => sum + role.active, 0) ?? 0
  const off = data?.roles.reduce((sum, role) => sum + role.inactive, 0) ?? 0
  return (
    <div className="space-y-5">
      <PageTitle title="System Overview">
        Accounts, facilities, services and security. Conversations are not part of this role.
      </PageTitle>
      <Figures
        label="Accounts and security"
        items={
          data && [
            { label: 'Active accounts', value: people, hint: `${off} switched off`, to: '/users' },
            { label: 'Signed in now', value: data.signed_in },
            { label: 'Locked accounts', value: data.locked_accounts, to: '/users', urgent: true },
            {
              label: 'Failed sign-ins',
              value: data.security.failed_sign_ins,
              hint: 'Last 7 days',
              to: '/administration?area=auth',
            },
            {
              label: 'Refused requests',
              value: data.security.refused,
              hint: 'Last 7 days',
              to: '/administration?area=access',
            },
            {
              label: 'Account changes',
              value: data.security.account_changes,
              hint: 'Last 7 days',
              to: '/administration?area=user',
            },
          ]
        }
      />
      <div className="grid items-start gap-5 xl:grid-cols-[1fr_420px]">
        <div className="min-w-0 space-y-5">
          <Card>
            <CardHeader
              title="Accounts by role"
              action={
                <Button asChild variant="outline" size="sm">
                  <Link to="/users">Manage accounts</Link>
                </Button>
              }
            />
            {data ? (
              <ul className="divide-y border-t">
                {data.roles.map((role) => (
                  <li key={role.role} className="flex justify-between gap-4 px-5 py-2.5">
                    <span className="font-medium">{role.label}</span>
                    <span className="tabular-nums">
                      {role.active} active
                      {role.inactive > 0 && (
                        <span className="text-muted-foreground">, {role.inactive} off</span>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <Skeleton className="mx-5 mb-5 h-36" />
            )}
          </Card>
          <FacilitiesCard />
          <section aria-label="Telephone register">
            <Counts counts={data?.telephones} />
          </section>
          <SecurityEvents />
        </div>
        <div className="min-w-0 space-y-5">
          <HealthCard />
          <Card>
            <CardHeader
              title="Security and retention"
              action={
                <Link to="/settings" className="text-[13px] text-primary hover:underline">
                  Settings
                </Link>
              }
            />
            {data && (
              <dl className="grid grid-cols-[1fr_auto] gap-y-1.5 px-5 pb-5">
                <dt className="text-muted-foreground">Automatic deletion</dt>
                <dd>{data.retention_enabled ? `After ${plural(data.retention_days, 'day')}` : 'Off'}</dd>
                <dt className="text-muted-foreground">Passwords changed, last 7 days</dt>
                <dd className="text-right tabular-nums">{data.security.password_changes}</dd>
                <dt className="text-muted-foreground">Settings changed, last 7 days</dt>
                <dd className="text-right tabular-nums">{data.security.settings_changes}</dd>
                <dt className="text-muted-foreground">Must choose a new password</dt>
                <dd className="text-right tabular-nums">{data.must_change_password}</dd>
              </dl>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}

function SecurityEvents() {
  const query = { page_size: 8 }
  const { data, error, refetch } = useQuery({
    queryKey: ['audit', query],
    queryFn: () => api.audit(query),
    refetchInterval: 15_000,
  })
  return (
    <Card>
      <CardHeader
        title="Latest audit entries"
        action={
          <Link to="/administration" className="text-[13px] text-primary hover:underline">
            Open the audit trail
          </Link>
        }
      />
      {error && !data ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : (
        <ul className="divide-y border-t">
          {data?.items.map((entry) => (
            <li key={entry.id} className="flex flex-wrap justify-between gap-x-4 px-5 py-2.5">
              <span>
                <span className="font-medium">{entry.user ?? 'System'}</span>, {actionLabel(entry.action)}{' '}
                <span className="font-mono text-[13px]">{entry.entity_id}</span>
                {!entry.success && <span className="ml-1.5 text-[13px] font-medium text-critical">Refused</span>}
              </span>
              <time dateTime={entry.created_at} className="text-[13px] text-muted-foreground">
                {formatRelative(entry.created_at)}
              </time>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
