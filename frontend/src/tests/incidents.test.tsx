import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { alertDetail, alertRow, incident, open, recording } from './helpers'

const page = (items: ReturnType<typeof alertRow>[]) => ({
  items,
  total: items.length,
  status_counts: { pending: items.length, acknowledged: 0, escalated: 0, resolved: 0 },
  page: 1,
  page_size: 20,
})
const noIncidents = async () => ({
  items: [],
  total: 0,
  status_counts: { open: 0, in_progress: 0, resolved: 0 },
  page: 1,
  page_size: 10,
})

describe('creating an incident', () => {
  it('needs a title and at least one alert, then opens the new incident', async () => {
    const createIncident = vi.fn(async () => incident({ code: 'INC-9' }))
    const user = open('/incidents', 'officer', {
      incidents: noIncidents,
      alerts: async () => page([alertRow(), alertRow({ code: 'ALT-2' })]),
      createIncident,
      incident: async () => incident({ code: 'INC-9', title: 'Same call booth' }),
    })
    await user.click(await screen.findByRole('button', { name: 'New incident' }))
    const window = within(screen.getByRole('dialog'))
    const submit = window.getByRole('button', { name: 'Create incident' })
    await user.type(window.getByRole('textbox', { name: 'Title' }), 'Same call booth')
    expect(submit).toBeDisabled()
    await user.click(await window.findByRole('checkbox', { name: /ALT-1/ }))
    await user.click(window.getByRole('checkbox', { name: /ALT-2/ }))
    await user.click(submit)
    expect(createIncident).toHaveBeenCalledWith({
      title: 'Same call booth',
      description: '',
      alert_codes: ['ALT-1', 'ALT-2'],
    })
    expect(await screen.findByRole('heading', { name: 'Same call booth' })).toBeVisible()
  })

  it('never mixes demo data with real records', async () => {
    const user = open('/incidents', 'officer', {
      incidents: noIncidents,
      alerts: async () => page([alertRow(), alertRow({ code: 'ALT-REAL', is_demo: false })]),
    })
    await user.click(await screen.findByRole('button', { name: 'New incident' }))
    const real = await screen.findByRole('checkbox', { name: /ALT-REAL/ })
    expect(real).toBeEnabled()
    await user.click(screen.getByRole('checkbox', { name: /ALT-1/ }))
    expect(real).toBeDisabled()
  })
})

describe('a recording without a location', () => {
  it('leaves no stray comma in the suggested title', async () => {
    const user = open('/alerts/ALT-1', 'officer', {
      alert: async () => alertDetail({ location: '', telephone: null }),
      recording: async () => recording({ has_audio: false, waveform: null }),
      alerts: async () => page([alertRow({ location: '', telephone: null })]),
    })
    await user.click(await screen.findByRole('button', { name: 'Create incident' }))
    const window = within(screen.getByRole('dialog'))
    expect(window.getByRole('textbox', { name: 'Title' })).toHaveValue('Threatening statement')
    expect(await window.findByRole('checkbox', { name: /ALT-1/ })).not.toHaveAccessibleName(/ ,/)
  })
})

describe('an incident', () => {
  it('cannot be closed while an alert is open', async () => {
    open('/incidents/INC-1', 'officer', { incident: async () => incident() })
    expect(await screen.findByRole('button', { name: 'Request closure' })).toBeDisabled()
    expect(screen.getByText(/1 of 2 alerts still open/)).toBeVisible()
  })

  it('is handed to the superintendent once every alert is closed', async () => {
    const requestClosure = vi.fn(async () => incident({ open_alerts: 0, closure_requested_at: '2026-12-29T11:00:00Z' }))
    const user = open('/incidents/INC-1', 'officer', {
      incident: async () => incident({ open_alerts: 0 }),
      requestClosure,
    })
    await user.click(await screen.findByRole('button', { name: 'Request closure' }))
    const window = within(screen.getByRole('dialog'))
    await user.type(window.getByRole('textbox'), 'Both reviewed')
    await user.click(window.getByRole('button', { name: 'Request closure' }))
    expect(requestClosure).toHaveBeenCalledWith('INC-1', 'Both reviewed')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it.each([
    ['Approve closure', 'Approve and close', 'resolveIncident'],
    ['Ask for further investigation', 'Send back', 'returnIncident'],
  ])('lets the superintendent decide: %s', async (button, confirm, call) => {
    const decide = vi.fn(async () => incident())
    const waiting = incident({
      open_alerts: 0,
      closure_requested_at: '2026-12-29T11:00:00Z',
      allowed_steps: ['resolve', 'return'],
    })
    const user = open('/incidents/INC-1', 'superintendent', {
      incident: async () => waiting,
      [call]: decide,
    })
    expect(await screen.findByText('Waiting for approval')).toBeVisible()
    await user.click(screen.getByRole('button', { name: button }))
    const window = within(screen.getByRole('dialog'))
    await user.type(window.getByRole('textbox'), 'Read the result')
    await user.click(window.getByRole('button', { name: confirm }))
    expect(decide).toHaveBeenCalledWith('INC-1', 'Read the result')
  })

  it('unlinks an alert only with a reason', async () => {
    const unlinkAlert = vi.fn(async () => incident())
    const user = open('/incidents/INC-1', 'officer', { incident: async () => incident(), unlinkAlert })
    await user.click(await screen.findByRole('button', { name: 'Unlink ALT-2' }))
    const window = within(screen.getByRole('dialog'))
    expect(window.getByRole('button', { name: 'Unlink alert' })).toBeDisabled()
    await user.type(window.getByRole('textbox'), 'Different people')
    await user.click(window.getByRole('button', { name: 'Unlink alert' }))
    expect(unlinkAlert).toHaveBeenCalledWith('INC-1', 'ALT-2', 'Different people')
  })

  it('shows no controls the server would refuse', async () => {
    open('/incidents/INC-1', 'officer', {
      incident: async () => incident({ status: 'resolved', allowed_steps: ['remark'] }),
    })
    await screen.findByRole('heading', { name: 'Repeated threats' })
    for (const name of [/Resolve/, /Reopen/, /Link alerts/, /Unlink/, 'Change', 'Start work'])
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
  })

  it('takes more alerts, leaving out ones that are already linked', async () => {
    const linkAlerts = vi.fn(async () => incident())
    const alerts = vi.fn(async () => page([alertRow({ code: 'ALT-3' })]))
    const user = open('/incidents/INC-1', 'officer', {
      incident: async () => incident(),
      alerts,
      linkAlerts,
    })
    await user.click(await screen.findByRole('button', { name: 'Link alerts' }))
    const window = within(screen.getByRole('dialog'))
    await user.click(await window.findByRole('checkbox', { name: /ALT-3/ }))
    await user.click(window.getByRole('button', { name: 'Link alerts' }))
    expect(alerts).toHaveBeenCalledWith(expect.objectContaining({ in_incident: false }))
    expect(linkAlerts).toHaveBeenCalledWith('INC-1', ['ALT-3'])
  })

  it('lets a senior officer change who is responsible, but never leaves nobody', async () => {
    const setIncidentOfficers = vi.fn(async () => incident())
    const person = {
      role_label: 'Officer',
      open_alerts: 0,
      pending_alerts: 0,
      can_be_assigned: true,
      open_incidents: 0,
    }
    const user = open('/incidents/INC-1', 'superintendent', {
      incident: async () => incident({ allowed_steps: ['assign'] }),
      officers: async () => [
        { ...person, id: 1, full_name: 'Kavya Hegde' },
        { ...person, id: 7, full_name: 'Imran Pasha' },
      ],
      setIncidentOfficers,
    })
    await user.click(await screen.findByRole('button', { name: 'Change' }))
    const window = within(screen.getByRole('dialog'))
    const submit = window.getByRole('button', { name: 'Save officers' })
    await user.click(await window.findByRole('checkbox', { name: /Kavya Hegde/ }))
    expect(submit).toBeDisabled()
    await user.click(window.getByRole('checkbox', { name: /Imran Pasha/ }))
    await user.click(submit)
    expect(setIncidentOfficers).toHaveBeenCalledWith('INC-1', [7])
  })
})

describe('from an alert', () => {
  it('is added to an incident that is still being worked on', async () => {
    const linkAlerts = vi.fn(async () => incident())
    const user = open('/alerts/ALT-1', 'officer', {
      alert: async () => alertDetail(),
      recording: async () => recording({ has_audio: false, waveform: null }),
      incidents: async () => ({
        ...(await noIncidents()),
        items: [
          incident(),
          incident({ code: 'INC-OLD', title: 'Closed case', status: 'resolved' }),
          incident({ code: 'INC-REAL', title: 'Real case', is_demo: false }),
        ],
      }),
      linkAlerts,
    })
    await user.click(await screen.findByRole('button', { name: 'Add to existing' }))
    const window = within(screen.getByRole('dialog'))
    await user.click(await window.findByRole('radio', { name: /INC-1/ }))
    expect(window.getAllByRole('radio')).toHaveLength(1)
    await user.click(window.getByRole('button', { name: 'Add to incident' }))
    expect(linkAlerts).toHaveBeenCalledWith('INC-1', ['ALT-1'])
  })

  it('is reopened with a reason', async () => {
    const reopenAlert = vi.fn(async () => alertDetail())
    const user = open('/alerts/ALT-1', 'officer', {
      alert: async () => alertDetail({ status: 'resolved', allowed_steps: ['remark', 'reopen'] }),
      recording: async () => recording({ has_audio: false, waveform: null }),
      reopenAlert,
    })
    await user.click(await screen.findByRole('button', { name: 'Reopen' }))
    const window = within(screen.getByRole('dialog'))
    await user.type(window.getByRole('textbox'), 'A clearer recording arrived')
    await user.click(window.getByRole('button', { name: 'Reopen' }))
    expect(reopenAlert).toHaveBeenCalledWith('ALT-1', 'A clearer recording arrived')
    expect(await screen.findByRole('button', { name: 'Acknowledge' })).toBeVisible()
  })
})
