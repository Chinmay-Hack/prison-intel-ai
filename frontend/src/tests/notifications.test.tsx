import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { alertSound } from '@/features/alerts/alert-sound'
import { api } from '@/lib/api'
import type { Notice, Notices } from '@/lib/types'
import { open } from './helpers'

const notice = (code: string, changes: Partial<Notice> = {}): Notice => ({
  code,
  category: 'emergency_distress',
  priority: 'high',
  telephone: null,
  call_active: false,
  created_at: '2026-12-30T10:00:00Z',
  ...changes,
})

let now: Notices
let play: ReturnType<typeof vi.spyOn>
beforeEach(() => {
  now = { unread: 1, newest: '2026-12-30T10:00:00Z', urgent: [notice('ALT-1')] }
  play = vi.spyOn(alertSound, 'play').mockImplementation(() => {})
})
afterEach(() => localStorage.clear())

const start = () => open('/profile', 'officer', { notices: async () => now })
const popups = () => within(screen.getByRole('region', { name: 'New alerts' })).queryAllByRole('alert')
const LATER = { timeout: 5000 }

it('shows a new urgent alert on any page, with a sound, until it is closed', async () => {
  const user = start()
  expect(await screen.findByText('unread')).toBeInTheDocument()
  expect(popups()).toHaveLength(0) // it was there before the page was opened
  expect(play).not.toHaveBeenCalled()

  now = { unread: 2, newest: '2026-12-30T10:00:00Z', urgent: [notice('ALT-2', { priority: 'critical' }), notice('ALT-1')] }
  await waitFor(() => expect(popups()).toHaveLength(1), LATER)
  expect(popups()[0]).toHaveTextContent('ALT-2')
  expect(screen.getByRole('link', { name: 'Review alert' })).toHaveAttribute('href', '/alerts/ALT-2')
  expect(play).toHaveBeenCalledExactlyOnceWith(true)

  await user.click(screen.getByRole('button', { name: 'Close the message about ALT-2' }))
  expect(popups()).toHaveLength(0)
}, 15_000)

it('speaks up again when an alert becomes critical, and stops when it was dealt with', async () => {
  start()
  await screen.findByText('unread')
  now = { unread: 1, newest: '2026-12-30T10:00:00Z', urgent: [notice('ALT-1', { priority: 'critical' })] }
  await waitFor(() => expect(popups()).toHaveLength(1), LATER)
  now = { unread: 0, newest: '2026-12-30T10:00:00Z', urgent: [] }
  await waitFor(() => expect(popups()).toHaveLength(0), LATER)
  expect(screen.queryByText('unread')).not.toBeInTheDocument()
}, 15_000)

it('stacks no more than three', async () => {
  start()
  await screen.findByText('unread')
  now = { unread: 6, newest: '2026-12-30T10:00:00Z', urgent: ['6', '5', '4', '3', '2', '1'].map((n) => notice(`ALT-${n}`)) }
  await waitFor(() => expect(popups()).toHaveLength(3), LATER)
  expect(screen.getByRole('link', { name: '2 more new alerts' })).toBeInTheDocument()
}, 15_000)

it('remembers that the sound was switched off', async () => {
  const user = start()
  const button = await screen.findByRole('button', { name: 'Alert sound' })
  expect(button).toHaveAttribute('aria-pressed', 'true')
  await user.click(button)
  expect(button).toHaveAttribute('aria-pressed', 'false')
  expect(alertSound.isOn()).toBe(false)
})

it.each(['analyst', 'admin'] as const)('asks for nothing on behalf of the %s', async (role) => {
  open('/profile', role)
  await screen.findAllByRole('heading', { name: /profile/i })
  expect(api.notices).not.toHaveBeenCalled()
  expect(screen.queryByRole('button', { name: 'Alert sound' })).not.toBeInTheDocument()
})
