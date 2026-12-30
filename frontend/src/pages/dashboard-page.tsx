import { useCan } from '@/features/auth/use-auth'
import { AdminDashboard } from '@/features/dashboard/admin-dashboard'
import { AnalystDashboard } from '@/features/dashboard/analyst-dashboard'
import { OfficerDashboard } from '@/features/dashboard/officer-dashboard'
import { SuperintendentDashboard } from '@/features/dashboard/superintendent-dashboard'

/** Every role starts on the work it is responsible for. */
export default function DashboardPage() {
  const can = useCan()
  if (can('users.manage')) return <AdminDashboard />
  if (can('alerts.assign')) return <SuperintendentDashboard />
  if (can('alerts.respond')) return <OfficerDashboard />
  return <AnalystDashboard />
}
