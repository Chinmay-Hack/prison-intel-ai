import { type ComponentType, lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router'
import { NAV_ITEMS } from '@/app/navigation'
import { AppShell } from '@/app/shell'
import { RequireAuth, RequirePermission } from '@/features/auth/guards'
import LoginPage from '@/pages/login-page'
import { NotFoundPage } from '@/pages/not-found-page'

const TranscriptPage = lazy(() => import('@/pages/transcript-page'))
const LiveSessionPage = lazy(() => import('@/pages/live-session-page'))
const AlertPage = lazy(() => import('@/pages/alert-page'))
const IncidentPage = lazy(() => import('@/pages/incident-page'))
const TelephonePage = lazy(() => import('@/pages/telephone-page'))
const FindingPage = lazy(() => import('@/pages/finding-page'))
const ProfilePage = lazy(() => import('@/pages/profile-page'))
const PAGES: Record<string, ComponentType> = {
  '/dashboard': lazy(() => import('@/pages/dashboard-page')),
  '/telephones': lazy(() => import('@/pages/telephones-page')),
  '/recordings': lazy(() => import('@/pages/recordings-page')),
  '/live': lazy(() => import('@/pages/live-page')),
  '/demo': lazy(() => import('@/pages/demo-page')),
  '/transcripts': lazy(() => import('@/pages/transcripts-page')),
  '/intelligence': lazy(() => import('@/pages/intelligence-page')),
  '/alerts': lazy(() => import('@/pages/alerts-page')),
  '/incidents': lazy(() => import('@/pages/incidents-page')),
  '/reports': lazy(() => import('@/pages/reports-page')),
  '/settings': lazy(() => import('@/pages/settings-page')),
  '/users': lazy(() => import('@/pages/users-page')),
  '/patterns': lazy(() => import('@/pages/patterns-page')),
  '/findings': lazy(() => import('@/pages/findings-page')),
  '/system-health': lazy(() => import('@/pages/system-health-page')),
  '/administration': lazy(() => import('@/pages/administration-page')),
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<AppShell />}>
          <Route index element={<Navigate to="/dashboard" replace />} />
          {NAV_ITEMS.map((item) => {
            const Page = PAGES[item.path]
            return (
              <Route key={item.path} element={<RequirePermission permission={item.permission} />}>
                <Route path={item.path} element={<Page />} />
              </Route>
            )
          })}
          <Route path="/profile" element={<ProfilePage />} />
          <Route element={<RequirePermission permission="live.view" />}>
            <Route path="/live/:code" element={<LiveSessionPage />} />
          </Route>
          <Route element={<RequirePermission permission="transcripts.view" />}>
            <Route path="/telephones/:code" element={<TelephonePage />} />
            <Route path="/transcripts/:code" element={<TranscriptPage />} />
            <Route path="/findings/:code" element={<FindingPage />} />
          </Route>
          <Route element={<RequirePermission permission="alerts.view" />}>
            <Route path="/alerts/:code" element={<AlertPage />} />
            <Route path="/incidents/:code" element={<IncidentPage />} />
          </Route>
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Route>
    </Routes>
  )
}
