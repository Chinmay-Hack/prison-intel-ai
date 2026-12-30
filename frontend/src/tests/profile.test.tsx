import { screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import * as photos from '@/lib/photo'
import type { Profile } from '@/lib/types'
import { open, refusal } from './helpers'

const profile = (changes: Partial<Profile> = {}): Profile => ({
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
  last_login_at: '2026-12-30T10:00:00Z',
  ...changes,
})

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:preview')
  URL.revokeObjectURL = vi.fn()
})

test('the user menu opens the profile page', async () => {
  const user = open('/nowhere', 'analyst', { profile: async () => profile() })
  await user.click(screen.getByRole('button', { name: /Nisha Rao/ }))
  await user.click(await screen.findByRole('menuitem', { name: 'My profile' }))
  expect(await screen.findByRole('heading', { name: 'My profile' })).toBeVisible()
  expect(await screen.findByLabelText('Full name')).toHaveValue('Nisha Rao')
})

test('saves details and shows the new name in the top bar', async () => {
  const saveProfile = vi.fn(async (details: object) => profile(details))
  const user = open('/profile', 'analyst', { profile: async () => profile(), saveProfile })
  const name = await screen.findByLabelText('Full name')
  expect(screen.getByRole('button', { name: 'Save details' })).toBeDisabled()
  await user.clear(name)
  await user.type(name, 'Nisha R. Rao')
  await user.type(screen.getByLabelText('Phone'), '0801234567')
  await user.click(screen.getByRole('button', { name: 'Save details' }))
  expect(await screen.findByText('Details saved')).toBeVisible()
  expect(saveProfile).toHaveBeenCalledWith({
    full_name: 'Nisha R. Rao',
    designation: '',
    email: '',
    phone: '0801234567',
  })
  expect(screen.getByRole('button', { name: /Nisha R. Rao/ })).toBeVisible()
})

test('says why details were refused and keeps what was typed', async () => {
  const user = open('/profile', 'analyst', {
    profile: async () => profile(),
    saveProfile: async () => Promise.reject(refusal(409, 'Another officer already uses this name.')),
  })
  const name = await screen.findByLabelText('Full name')
  await user.type(name, 'x')
  await user.click(screen.getByRole('button', { name: 'Save details' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Another officer already uses this name.')
  expect(name).toHaveValue('Nisha Raox')
})

test('a photo is previewed first, then saved, then can be removed', async () => {
  const small = new Blob(['small'])
  vi.spyOn(photos, 'squarePhoto').mockResolvedValue(small)
  const savePhoto = vi.fn(async () => profile({ photo_changed_at: '2026-12-30T11:00:00Z' }))
  const removePhoto = vi.fn(async () => profile())
  const user = open('/profile', 'analyst', { profile: async () => profile(), savePhoto, removePhoto })
  await user.upload(await screen.findByLabelText('Profile photo'), new File(['x'], 'me.png', { type: 'image/png' }))
  expect(await screen.findByText(/not saved yet/)).toBeVisible()
  expect(savePhoto).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Save photo' }))
  await user.click(await screen.findByRole('button', { name: 'Remove photo' }))
  expect(savePhoto).toHaveBeenCalledWith(small)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Add photo' })).toBeVisible())
  expect(removePhoto).toHaveBeenCalled()
})

test('a file that is no photo is explained', async () => {
  vi.spyOn(photos, 'squarePhoto').mockRejectedValue(new Error('no'))
  const user = open('/profile', 'analyst', { profile: async () => profile() })
  await user.upload(await screen.findByLabelText('Profile photo'), new File(['x'], 'me.png', { type: 'image/png' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('cannot be opened as a photo')
  expect(screen.queryByRole('button', { name: 'Save photo' })).toBeNull()
})
