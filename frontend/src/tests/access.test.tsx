import { screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { api } from '@/lib/api'
import type { DashboardOverview } from '@/lib/types'
import { alertRow, open } from './helpers'

const NO_ACCESS = /Your role does not have access to this screen/

describe('roles', () => {
  it.each(['/alerts', '/alerts/ALT-1', '/incidents', '/incidents/INC-1', '/administration'])(
    'an administrator cannot open conversations or another role the audit trail: %s',
    async (path) => {
      open(path, path === '/administration' ? 'analyst' : 'admin')
      expect(await screen.findByText(NO_ACCESS)).toBeVisible()
      for (const call of [api.alerts, api.alert, api.incidents, api.incident, api.audit])
        expect(call).not.toHaveBeenCalled()
    },
  )

  it('an ordinary officer cannot open the audit trail', async () => {
    open('/administration', 'officer')
    expect(await screen.findByText(NO_ACCESS)).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Audit and Security' })).not.toBeInTheDocument()
  })

  it('an administrator reads the audit trail, with no way to change it', async () => {
    open('/administration', 'admin', {
      audit: async () => ({
        items: [
          {
            id: 1,
            created_at: '2026-12-29T10:00:00Z',
            user: 'Kavya Hegde',
            username: 'officer',
            action: 'alert.refused',
            entity_type: 'alert',
            entity_id: 'ALT-1',
            detail: { from: 'pending', to: 'acknowledged', reason: 'Not yours' },
            success: false,
            ip_address: null,
          },
          {
            id: 2,
            created_at: '2026-12-29T10:00:00Z',
            user: null,
            username: null,
            action: 'live.ended',
            entity_type: 'live',
            entity_id: 'LIVE-1',
            detail: { reason: 'finished' },
            success: true,
            ip_address: null,
          },
        ],
        total: 2,
        page: 1,
        page_size: 20,
      }),
    })
    const row = (await screen.findByText('ALT-1')).closest('tr')!
    for (const text of ['Kavya Hegde', 'Alert refused', 'pending to acknowledged', 'Not yours'])
      expect(row).toHaveTextContent(text)
    expect(within(row).queryByRole('button')).not.toBeInTheDocument()
    expect(screen.getByText('LIVE-1').closest('tr')).toHaveTextContent('SystemLive ended')
  })
})

describe('dashboard', () => {
  const zero = { value: 0, previous: null }
  const none = { critical: 0, high: 0, medium: 0, low: 0 }
  const overview: DashboardOverview = {
    range: { start: '2026-12-01', end: '2026-12-29', previous_start: '', previous_end: '' },
    kpis: {
      recordings_analyzed: zero,
      flagged_conversations: 0,
      active_sessions: 0,
      total_alerts: { value: 23, previous: 20 },
      pending_reviews: { value: 9, by_priority: { ...none, high: 9 } },
      acknowledged: 6,
      escalated: 4,
      open_incidents: 2,
      high_priority: { value: 1, previous: 0, open: 1 },
      critical: { value: 7, open: 5 },
      emergency: { value: 8, open: 0 },
      resolved: { value: 3, previous: 0, median_hours_to_resolve: 5 },
    },
    categories: [],
    telephones: { total: 5, active: 4, inactive: 1, connected: 3, disconnected: 1, calls: 0 },
    trend_bucket: 'day',
    trend: [],
    processing: {
      completed: 0,
      processing: 0,
      queued: 0,
      failed: 0,
      audio_hours: 0,
      median_processing_seconds: null,
      speed_factor: null,
      languages: [],
    },
    contains_demo_data: true,
  }

  it('counts every status, filters by it and shows officer activity', async () => {
    const alerts = vi.fn(async () => ({
      items: [alertRow()],
      total: 1,
      status_counts: { pending: 9, acknowledged: 6, escalated: 4, resolved: 3 },
      page: 1,
      page_size: 8,
    }))
    const user = open('/dashboard', 'superintendent', {
      overview: async () => overview,
      alerts,
      activity: async () => [
        {
          id: 1,
          record: 'incident',
          code: 'INC-1',
          action: 'started',
          title: 'Repeated threats',
          actor: 'Imran Pasha',
          note: null,
          created_at: '2026-12-29T10:00:00Z',
          is_demo: true,
        },
      ],
    })
    for (const [label, value] of [['Acknowledged', '6'], ['Escalated', '4'], ['Resolved', '3'], ['Open incidents', '2'], ['Critical alerts', '7'], ['Emergency or distress', '8']]) {
      const heading = await screen.findByRole('heading', { name: label })
      expect(heading.parentElement!.parentElement).toHaveTextContent(value)
    }
    expect(await screen.findByRole('link', { name: 'INC-1' })).toHaveAttribute('href', '/incidents/INC-1')
    expect(screen.getByText('Imran Pasha').parentElement).toHaveTextContent('started work on INC-1')

    await user.click(screen.getByRole('button', { name: 'Show escalated alerts' }))
    expect(alerts).toHaveBeenLastCalledWith(expect.objectContaining({ status: 'escalated' }))
  })
})
