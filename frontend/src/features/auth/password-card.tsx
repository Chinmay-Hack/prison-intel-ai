import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Circle, CircleCheck } from 'lucide-react'
import { useState } from 'react'
import { Check, Field } from '@/components/field'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { api, errorMessage } from '@/lib/api'
import { passwordRules } from '@/lib/password'
import type { User } from '@/lib/types'
import { cn } from '@/lib/utils'
import { SIGN_IN_NOTICE_KEY, setSignedInUser } from './use-auth'

const EMPTY = { current: '', next: '', confirm: '' }

export function PasswordCard({ user }: { user: User }) {
  const client = useQueryClient()
  const [form, setForm] = useState(EMPTY)
  const [shown, setShown] = useState(false)
  const save = useMutation({
    mutationFn: () => api.changePassword(form.current, form.next, form.confirm),
    gcTime: 0,
    onSuccess: () => {
      // The server has ended every session, so this leads to the sign-in page.
      setSignedInUser(client, null)
      client.setQueryData(SIGN_IN_NOTICE_KEY, 'Password changed. Sign in with your new password.')
    },
  })
  const rules = passwordRules(form.next, [user.username, ...user.full_name.split(' ')])
  const different = form.confirm !== '' && form.confirm !== form.next
  const ready = form.current !== '' && rules.every((rule) => rule.met) && form.confirm === form.next
  const field = (name: keyof typeof EMPTY, autoComplete: string) => ({
    type: shown ? 'text' : 'password',
    value: form[name],
    maxLength: 200,
    autoComplete,
    required: true,
    onChange: (event: { target: { value: string } }) => {
      setForm({ ...form, [name]: event.target.value })
      save.reset()
    },
  })
  return (
    <Card>
      <CardHeader
        title="Change password"
        description="You will be signed out on every device and sign in again with the new password"
      />
      <form
        className="space-y-4 px-5 pb-5"
        onSubmit={(event) => {
          event.preventDefault()
          if (ready && !save.isPending) save.mutate()
        }}
      >
        {/* Tells password managers whose password this is. */}
        <input type="text" autoComplete="username" value={user.username} readOnly hidden />
        <div className="sm:w-1/2 sm:pr-2">
          <Field label="Current password">
            {(id) => <Input id={id} {...field('current', 'current-password')} />}
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="New password">
            {(id) => <Input id={id} {...field('next', 'new-password')} />}
          </Field>
          <Field label="Confirm new password">
            {(id) => (
              <>
                <Input
                  id={id}
                  aria-invalid={different}
                  aria-describedby={`${id}-problem`}
                  {...field('confirm', 'new-password')}
                />
                <p id={`${id}-problem`} className="mt-1 text-[13px] text-destructive">
                  {different && 'The two new passwords are not the same.'}
                </p>
              </>
            )}
          </Field>
        </div>
        <ul aria-label="Rules for the new password" className="grid gap-x-4 gap-y-1 text-[13px] sm:grid-cols-2">
          {rules.map(({ label, met }) => {
            const Icon = met ? CircleCheck : Circle
            return (
              <li key={label} className={cn('flex items-center gap-1.5', !met && 'text-muted-foreground')}>
                <Icon aria-hidden className={cn('size-3.5 shrink-0', met && 'text-ok')} />
                {label}
                <span className="sr-only">{met ? ', met' : ', not met yet'}</span>
              </li>
            )
          })}
        </ul>
        <Check checked={shown} onChange={setShown} label="Show passwords" />
        <Button type="submit" disabled={!ready || save.isPending}>
          {save.isPending ? 'Changing' : 'Change password'}
        </Button>
        {save.error && (
          <p role="alert" className="text-destructive">
            {errorMessage(save.error)}
          </p>
        )}
      </form>
    </Card>
  )
}
