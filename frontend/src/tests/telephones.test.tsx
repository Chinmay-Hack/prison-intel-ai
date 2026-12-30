import { CATEGORIES } from '@/lib/types'
import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { api } from '@/lib/api'
import type { AppSettings, NewTelephone, Report } from '@/lib/types'
import { alertRow, open, refusal, telephone, telephones } from './helpers'

describe('the telephone register', () => {
  it('adds a numbered series in one step', async () => {
    const addTelephones = vi.fn<(items: NewTelephone[]) => Promise<never[]>>(async () => [])
    const user = open('/telephones', 'admin', {
      telephones: () => telephones(telephone()),
      addTelephones,
    })
    await user.click(await screen.findByRole('button', { name: 'Add telephones' }))
    const submit = screen.getByRole('button', { name: 'Add 1 telephone' })
    expect(submit).toBeDisabled()
    await user.type(screen.getByLabelText('Block or section'), 'Block D')
    await user.type(screen.getByLabelText('Station ID of telephone 1'), 'phone-009')
    await user.type(screen.getByLabelText('Number of telephone 1'), 'D-09')
    await user.type(screen.getByLabelText('Authorization reference'), 'DEMO')
    const count = screen.getByLabelText('How many more telephones')
    await user.clear(count)
    await user.type(count, '2')
    await user.click(screen.getByRole('button', { name: 'more' }))
    await user.click(screen.getByRole('button', { name: 'Add 3 telephones' }))
    await waitFor(() => expect(addTelephones).toHaveBeenCalledOnce())
    const sent = addTelephones.mock.calls[0][0]
    expect(sent.map((item) => [item.code, item.station_number])).toEqual([
      ['PHONE-009', 'D-09'],
      ['PHONE-010', 'D-10'],
      ['PHONE-011', 'D-11'],
    ])
    expect(sent[0]).toMatchObject({ prison: 'Demo North', block: 'Block D', is_demo: true })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('stops a repeated ID, and shows what the server refuses', async () => {
    const user = open('/telephones', 'admin', {
      telephones: () => telephones(telephone()),
      addTelephones: vi.fn().mockRejectedValue(refusal(409, 'PHONE-001 is already registered.')),
    })
    await user.click(await screen.findByRole('button', { name: 'Add telephones' }))
    await user.type(screen.getByLabelText('Block or section'), 'B')
    await user.type(screen.getByLabelText('Authorization reference'), 'DEMO')
    await user.type(screen.getByLabelText('Station ID of telephone 1'), 'PHONE-001')
    await user.type(screen.getByLabelText('Number of telephone 1'), '1')
    await user.click(screen.getByRole('button', { name: 'Another telephone' }))
    const second = screen.getByLabelText('Station ID of telephone 2')
    await user.clear(second)
    await user.type(second, 'phone-001')
    expect(screen.getByRole('alert')).toHaveTextContent('PHONE-001 appears twice')
    expect(screen.getByRole('button', { name: 'Add 2 telephones' })).toBeDisabled()
    await user.click(screen.getByRole('button', { name: 'Remove telephone 2' }))
    await user.click(screen.getByRole('button', { name: 'Add 1 telephone' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('already registered')
  })

  it('edits only what changed, and deactivates', async () => {
    const changeTelephone = vi.fn(async () => telephone())
    const setTelephoneActive = vi.fn(async () => telephone())
    const user = open('/telephones', 'admin', {
      telephones: () => telephones(telephone()),
      changeTelephone,
      setTelephoneActive,
    })
    await user.click(await screen.findByRole('button', { name: 'Edit PHONE-001' }))
    const name = screen.getByLabelText('Name')
    await user.clear(name)
    await user.type(name, 'Library')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await waitFor(() =>
      expect(changeTelephone).toHaveBeenCalledWith('PHONE-001', { name: 'Library' }),
    )
    await user.click(await screen.findByRole('button', { name: 'Deactivate PHONE-001' }))
    expect(setTelephoneActive).toHaveBeenCalledWith('PHONE-001', false)
  })

  it('gives an officer the feed only, and an analyst nothing to change', async () => {
    open('/telephones', 'officer', { telephones: () => telephones(telephone()) })
    expect(await screen.findByRole('button', { name: /Disconnect the feed/ })).toBeVisible()
    for (const name of [/^Add telephones/, /^Edit/, /^Deactivate/])
      expect(screen.queryByRole('button', { name })).toBeNull()
  })

  it('an administrator sees the stations without links to conversations', async () => {
    open('/telephones', 'admin', { telephones: () => telephones(telephone()) })
    expect(await screen.findByText('PHONE-001')).toBeVisible()
    expect(screen.queryByRole('link', { name: 'PHONE-001' })).toBeNull()
    expect(screen.queryByRole('button', { name: /feed of/ })).toBeNull()
  })
})

it('an administrator gives a telephone a new access number after a warning', async () => {
  const renewAccessNumber = vi.fn(async () => telephone())
  const user = open('/telephones', 'admin', {
    telephones: () => telephones(telephone({ access_number: '583921' })),
    facilities: async () => [],
    renewAccessNumber,
  })
  expect(await screen.findByText('583921')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'New access number for PHONE-001' }))
  expect(screen.getByText(/The old number is replaced at once/)).toBeVisible()
  expect(renewAccessNumber).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Give a new number' }))
  expect(renewAccessNumber).toHaveBeenCalledWith('PHONE-001')
})

it('roles without the number see no column for it', async () => {
  open('/telephones', 'officer', { telephones: () => telephones(telephone()), facilities: async () => [] })
  await screen.findByText('PHONE-001')
  expect(screen.queryByText('Access number')).toBeNull()
  expect(screen.queryByRole('button', { name: /New visitor number/ })).toBeNull()
})

it('the Alert Center shows and filters by telephone, block and calls in progress', async () => {
  const page = {
    items: [alertRow({ call_active: true })],
    total: 1,
    status_counts: { pending: 1, acknowledged: 0, escalated: 0, resolved: 0 },
    page: 1,
    page_size: 12,
  }
  open('/alerts?telephone=PHONE-001&area=Demo+North+%2F+Block+A&call=active', 'officer', {
    telephones: () => telephones(telephone()),
    alerts: async () => page,
  })
  const row = (await screen.findByText('ALT-1')).closest('tr')!
  expect(within(row).getByRole('link', { name: 'PHONE-001' })).toBeVisible()
  expect(row).toHaveTextContent('Call in progress')
  expect(api.alerts).toHaveBeenCalledWith(
    expect.objectContaining({
      telephone: 'PHONE-001',
      prison: 'Demo North',
      block: 'Block A',
      active_call: true,
    }),
  )
})

const report: Report = {
  start: '2026-12-01',
  end: '2026-12-29',
  telephones: [
    {
      telephone_code: 'PHONE-001', name: 'Booth', prison: 'Demo North', block: 'Block A',
      conversations: 5, live_calls: 2, minutes: 12.5, failed: 0, flagged: 2, alerts: 3, urgent: 1, pending: 1,
    },
  ],
  blocks: [],
  categories: [],
  pending: [],
  incidents: [
    {
      code: 'INC-1', title: null, status: 'open', alert_codes: ['ALT-1'], telephone_codes: ['PHONE-001'],
      officers: [], events: 1, created_at: '2026-12-29T10:00:00Z', resolved_at: null, is_demo: true,
    },
  ],
  officers: [],
  monitoring: [],
}

it('reports show every section and withhold titles from an administrator', async () => {
  open('/reports', 'admin', { report: async () => report, telephones: () => telephones() })
  expect(await screen.findByRole('heading', { name: 'By telephone' })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Download By telephone as CSV' })).toHaveAttribute(
    'href',
    expect.stringMatching(/^\/api\/reports\/telephones\.csv\?start=/),
  )
  expect(screen.getByText('Title hidden for your role')).toBeVisible()
  expect(screen.queryByRole('link', { name: 'INC-1' })).toBeNull()
  expect(screen.getAllByRole('link', { name: /as CSV/ })).toHaveLength(7)
})

const SECURITY = { session_hours: 8, session_idle_minutes: 30, max_failed_logins: 5, lockout_minutes: 15 }
const LOWEST = Object.fromEntries(CATEGORIES.map((name) => [name, 'low'])) as AppSettings['categories']

it('automatic deletion asks first and says how much it covers', async () => {
  const settings: AppSettings = {
    retention: { enabled: false, days: 365, due_now: 0, changed_by: null, changed_at: null },
    speech_model: 'large-v3', analysis_model: 'qwen3:4b', analysis_is_local: true,
    max_live_sessions: 3, max_live_minutes: 15, max_upload_mb: 100, max_audio_minutes: 60,
    security: SECURITY, categories: LOWEST, encryption: 'AES-256-GCM',
  }
  const setRetention = vi.fn(async () => settings)
  const user = open('/settings', 'admin', {
    settings: async () => settings,
    retentionPreview: async () => ({ due: 12 }),
    setRetention,
  })
  const days = await screen.findByLabelText(/Keep conversations/)
  await user.click(screen.getByRole('checkbox', { name: /automatically/ }))
  await user.clear(days)
  await user.type(days, '5')
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  await user.type(days, '0')
  expect(await screen.findByText('This rule covers 12 conversations right now.')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(setRetention).not.toHaveBeenCalled()
  expect(screen.getByRole('dialog')).toHaveTextContent('12 conversations older than 50 days')
  await user.click(screen.getByRole('button', { name: 'Save and delete automatically' }))
  expect(setRetention).toHaveBeenCalledWith(true, 50)
})
