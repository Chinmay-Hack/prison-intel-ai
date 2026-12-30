import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import type { Account, AnalystFinding } from '@/lib/types'
import { open, type RoleName } from './helpers'

const menu = async () =>
  within(await screen.findByRole('navigation', { name: 'Main' }))
    .getAllByRole('link')
    .map((link) => link.textContent)

describe('every role has its own menu', () => {
  it.each<[RoleName, string[]]>([
    [
      'admin',
      ['System Overview', 'User Accounts', 'Facilities and Telephones', 'Reports', 'Audit and Security', 'System Health', 'Settings'],
    ],
    [
      'superintendent',
      [
        'Operations Overview', 'Live Calls', 'Transcripts', 'AI Intelligence', 'Alert Center', 'Incidents',
        'Analyst Findings', 'Reports',
      ],
    ],
    [
      'officer',
      [
        'My Work', 'Telephones', 'Live Monitoring', 'Recorded Audio', 'Transcripts',
        'Alert Center', 'My Incidents', 'Analyst Findings',
      ],
    ],
    [
      'analyst',
      [
        'Analysis Overview', 'Transcript Search', 'AI Intelligence', 'Patterns and Comparison', 'Alert Center',
        'Incidents', 'My Findings', 'Reports',
      ],
    ],
  ])('%s', async (role, expected) => {
    open('/nowhere', role)
    const shown = await menu()
    expect([...shown].sort()).toEqual([...expected].sort())
  })
})

describe('every role starts on its own dashboard', () => {
  it.each<[RoleName, string, string]>([
    ['admin', 'System Overview', 'adminDashboard'],
    ['superintendent', 'Operations Overview', 'superintendentDashboard'],
    ['officer', 'My Work', 'officerDashboard'],
    ['analyst', 'Analysis Overview', 'analystDashboard'],
  ])('%s', async (role, title, call) => {
    const never = () => new Promise<never>(() => {})
    const calls = Object.fromEntries(
      ['adminDashboard', 'superintendentDashboard', 'officerDashboard', 'analystDashboard'].map((name) => [
        name,
        vi.fn(never),
      ]),
    )
    open('/dashboard', role, calls)
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeVisible()
    for (const [name, mock] of Object.entries(calls)) expect(mock).toHaveBeenCalledTimes(name === call ? 1 : 0)
  })
})

describe('screens of another role stay closed', () => {
  it.each<[RoleName, string]>([
    ['admin', '/transcripts'],
    ['admin', '/alerts/ALT-1'],
    ['admin', '/live'],
    ['superintendent', '/users'],
    ['superintendent', '/settings'],
    ['admin', '/demo'],
    ['superintendent', '/demo'],
    ['analyst', '/demo'],
    ['superintendent', '/system-health'],
    ['officer', '/system-health'],
    ['analyst', '/system-health'],
    ['superintendent', '/administration'],
    ['officer', '/users'],
    ['officer', '/patterns'],
    ['officer', '/reports'],
    ['analyst', '/live'],
    ['analyst', '/users'],
    ['analyst', '/demo'],
  ])('%s, %s', async (role, path) => {
    open(path, role)
    expect(await screen.findByText(/access|permission|role/i, { selector: 'main *' })).toBeVisible()
  })
})

const account = (changes: Partial<Account> = {}): Account => ({
  id: 9,
  username: 'imran',
  full_name: 'Imran Pasha',
  role: 'officer',
  role_label: 'Monitoring Officer',
  designation: '',
  all_facilities: false,
  facility_codes: ['FAC-001'],
  is_active: true,
  is_locked: false,
  must_change_password: false,
  open_alerts: 2,
  created_at: '2026-12-01T10:00:00Z',
  last_login_at: null,
  is_demo: true,
  ...changes,
})

describe('accounts', () => {
  const calls = {
    accounts: async () => [account(), account({ id: 4, username: 'admin', full_name: 'Demo Admin' })],
    roles: async () => [{ name: 'officer', label: 'Monitoring Officer', description: '', permissions: [] }],
    facilities: async () => [],
  }
  it('offers no way to change your own account', async () => {
    open('/users', 'admin', calls)
    expect(await screen.findByRole('button', { name: 'Edit Imran Pasha' })).toBeVisible()
    expect(screen.queryByRole('button', { name: /(Edit|for|off|on) Demo Admin/ })).not.toBeInTheDocument()
    expect(screen.getByText(/Your own account/)).toBeVisible()
  })

  it('asks before switching somebody off', async () => {
    const setAccountActive = vi.fn(async () => account({ is_active: false }))
    const user = open('/users', 'admin', { ...calls, setAccountActive })
    await user.click(await screen.findByRole('button', { name: 'Switch off Imran Pasha' }))
    expect(setAccountActive).not.toHaveBeenCalled()
    const window = within(screen.getByRole('dialog'))
    expect(window.getByText(/2 open alerts stay assigned/)).toBeVisible()
    await user.click(window.getByRole('button', { name: 'Switch off' }))
    expect(setAccountActive).toHaveBeenCalledWith(9, false)
  })
})

const finding: AnalystFinding = {
  code: 'FND-1',
  title: 'Same block, same hour',
  author: 'Nisha Rao',
  recipient: 'Arvind Kulkarni',
  facility: null,
  records: 1,
  created_at: '2026-12-29T10:00:00Z',
  answered_at: null,
  body: 'Three calls mention it.',
  recording_codes: ['REC-1'],
  alert_codes: [],
  answer: null,
  answered_by: null,
  can_answer: true,
}

describe('findings', () => {
  it('are sent with the record they rest on', async () => {
    const submitFinding = vi.fn(async () => finding)
    const user = open('/findings?recording=REC-1', 'analyst', {
      findings: async () => ({ items: [], total: 0, page: 1, page_size: 15 }),
      findingRecipients: async () => [{ id: 2, full_name: 'Arvind Kulkarni', role_label: 'Superintendent' }],
      submitFinding,
      finding: async () => finding,
    })
    const window = within(await screen.findByRole('dialog'))
    await user.type(window.getByRole('textbox', { name: 'Title' }), finding.title)
    await user.type(window.getByRole('textbox', { name: /What you found/ }), finding.body)
    const send = window.getByRole('button', { name: 'Send finding' })
    expect(send).toBeDisabled()
    await user.click(await window.findByRole('combobox', { name: 'Send to' }))
    await user.click(await screen.findByRole('option', { name: /Arvind Kulkarni/ }))
    await user.click(send)
    expect(submitFinding).toHaveBeenCalledWith({
      title: finding.title,
      body: finding.body,
      recipient_id: 2,
      alert_codes: [],
      recording_codes: ['REC-1'],
    })
    expect(await screen.findByRole('heading', { level: 1, name: finding.title })).toBeVisible()
  })

  it('are answered by the person they were sent to', async () => {
    const answerFinding = vi.fn(async () => ({ ...finding, answer: 'We look into it', can_answer: false }))
    const user = open('/findings/FND-1', 'superintendent', { finding: async () => finding, answerFinding })
    await user.click(await screen.findByRole('button', { name: 'Answer' }))
    await user.type(within(screen.getByRole('dialog')).getByRole('textbox'), 'We look into it')
    await user.click(screen.getByRole('button', { name: 'Send answer' }))
    expect(answerFinding).toHaveBeenCalledWith('FND-1', 'We look into it')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })
})
