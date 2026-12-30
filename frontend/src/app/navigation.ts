import {
  Activity,
  AudioLines,
  BellRing,
  BrainCircuit,
  ChartColumn,
  ClipboardList,
  FileText,
  FlaskConical,
  LayoutDashboard,
  Lightbulb,
  type LucideIcon,
  Phone,
  Radio,
  Settings,
  ShieldCheck,
  UsersRound,
  Waypoints,
} from 'lucide-react'
import type { Permission } from '@/lib/types'

type Can = (permission: Permission) => boolean

export interface NavItem {
  path: string
  /** The same screen can serve a different purpose for another role. */
  label: string | ((can: Can) => string)
  /** Leaves it out of the menu. The screen itself stays reachable through links. */
  hidden?: (can: Can) => boolean
  icon: LucideIcon
  permission: Permission
}

export const NAVIGATION: { heading: string | ((can: Can) => string); items: NavItem[] }[] = [
  {
    heading: 'Overview',
    items: [
      {
        path: '/dashboard',
        label: (can) =>
          can('users.manage')
            ? 'System Overview'
            : can('alerts.assign')
              ? 'Operations Overview'
              : can('alerts.respond')
                ? 'My Work'
                : 'Analysis Overview',
        icon: LayoutDashboard,
        permission: 'dashboard.view',
      },
    ],
  },
  {
    heading: (can) => (can('users.manage') ? 'Setup' : 'Monitoring'),
    items: [
      { path: '/users', label: 'User Accounts', icon: UsersRound, permission: 'users.manage' },
      {
        path: '/telephones',
        label: (can) => (can('telephones.manage') ? 'Facilities and Telephones' : 'Telephones'),
        hidden: (can) => !can('telephones.manage') && !can('monitoring.manage'),
        icon: Phone,
        permission: 'dashboard.view',
      },
      {
        path: '/recordings',
        label: 'Recorded Audio',
        icon: AudioLines,
        permission: 'recordings.upload',
      },
      {
        path: '/live',
        label: (can) => (can('monitoring.manage') ? 'Live Monitoring' : 'Live Calls'),
        icon: Radio,
        permission: 'live.view',
      },
      {
        path: '/demo',
        label: 'Demo and Testing',
        // Internal: opened from the Live Monitoring screen, and the server still checks the role.
        hidden: () => true,
        icon: FlaskConical,
        permission: 'monitoring.manage',
      },
    ],
  },
  {
    heading: 'Investigation',
    items: [
      {
        path: '/transcripts',
        label: (can) => (can('analysis.run') ? 'Transcript Search' : 'Transcripts'),
        icon: FileText,
        permission: 'transcripts.view',
      },
      {
        path: '/intelligence',
        label: 'AI Intelligence',
        icon: BrainCircuit,
        permission: 'intelligence.view',
      },
      {
        path: '/patterns',
        label: 'Patterns and Comparison',
        icon: Waypoints,
        permission: 'analysis.run',
      },
      {
        path: '/alerts',
        label: 'Alert Center',
        icon: BellRing,
        permission: 'alerts.view',
      },
      {
        path: '/incidents',
        label: (can) => (can('alerts.respond') ? 'My Incidents' : 'Incidents'),
        icon: ClipboardList,
        permission: 'alerts.view',
      },
      {
        path: '/findings',
        label: (can) => (can('findings.submit') ? 'My Findings' : 'Analyst Findings'),
        icon: Lightbulb,
        permission: 'transcripts.view',
      },
    ],
  },
  {
    heading: (can) => (can('settings.manage') ? 'Administration' : 'Oversight'),
    items: [
      {
        path: '/reports',
        label: 'Reports',
        icon: ChartColumn,
        permission: 'reports.view',
      },
      {
        path: '/administration',
        label: 'Audit and Security',
        icon: ShieldCheck,
        permission: 'audit.view',
      },
      {
        path: '/system-health',
        label: 'System Health',
        icon: Activity,
        permission: 'settings.manage',
      },
      {
        path: '/settings',
        label: 'Settings',
        icon: Settings,
        permission: 'settings.manage',
      },
    ],
  },
]

export const NAV_ITEMS = NAVIGATION.flatMap((group) => group.items)
