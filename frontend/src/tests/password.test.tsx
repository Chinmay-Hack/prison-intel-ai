import { screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { api } from '@/lib/api'
import type { Profile } from '@/lib/types'
import { open, refusal } from './helpers'

const NEW = 'River!Lantern-482'
const profile = async (): Promise<Profile> => ({
  id: 3,
  username: 'analyst',
  full_name: 'Nisha Rao',
  role: 'analyst',
  role_label: 'Reports Analyst',
  permissions: ['dashboard.view', 'reports.view'],
  is_demo: true,
  photo_changed_at: null,
  must_change_password: false,
  all_facilities: true,
  facilities: [],
  designation: '',
  email: '',
  phone: '',
  created_at: '2026-12-01T10:00:00Z',
  last_login_at: null,
})
const button = () => screen.getByRole('button', { name: 'Change password' })

async function fill(user: ReturnType<typeof open>, current: string, next: string, confirm = next) {
  await user.type(await screen.findByLabelText('Current password'), current)
  await user.type(screen.getByLabelText('New password'), next)
  await user.type(screen.getByLabelText('Confirm new password'), confirm)
}

test('changes the password, signs out and says so on the sign-in page', async () => {
  const changePassword = vi.fn(async () => ({}) as Awaited<ReturnType<typeof api.changePassword>>)
  const user = open('/profile', 'analyst', { profile, changePassword })
  await fill(user, 'old one', NEW)
  await user.click(button())
  expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
  expect(screen.getByRole('status')).toHaveTextContent('Password changed. Sign in with your new password.')
  expect(changePassword).toHaveBeenCalledWith('old one', NEW, NEW)
})

test('a refusal is shown and the officer stays signed in', async () => {
  const user = open('/profile', 'analyst', {
    profile,
    changePassword: async () => Promise.reject(refusal(400, 'Your current password is not correct.')),
  })
  await fill(user, 'wrong', NEW)
  await user.click(button())
  expect(await screen.findByRole('alert')).toHaveTextContent('Your current password is not correct.')
  expect(screen.getByRole('heading', { name: 'My profile' })).toBeVisible()
})

test.each([
  ['too short', 'Short!1a'],
  ['no capital', 'river!lantern-482'],
  ['no number', 'River!Lantern-xyz'],
  ['no symbol', 'RiverLantern4829'],
  ['holds the name', 'River!Nisha-48291'],
])('the button stays off: %s', async (_, weak) => {
  const user = open('/profile', 'analyst', { profile })
  await fill(user, 'old one', weak)
  expect(button()).toBeDisabled()
})

test('the confirmation must match, and passwords are hidden until asked', async () => {
  const user = open('/profile', 'analyst', { profile })
  await fill(user, 'old one', NEW, `${NEW}x`)
  expect(screen.getByText('The two new passwords are not the same.')).toBeVisible()
  expect(button()).toBeDisabled()
  expect(screen.getByLabelText('New password')).toHaveAttribute('type', 'password')
  await user.type(screen.getByLabelText('Confirm new password'), '{Backspace}')
  await waitFor(() => expect(button()).toBeEnabled())
  await user.click(screen.getByLabelText('Show passwords'))
  expect(screen.getByLabelText('New password')).toHaveAttribute('type', 'text')
})
