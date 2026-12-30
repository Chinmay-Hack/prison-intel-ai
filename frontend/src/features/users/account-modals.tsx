import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Check, Field } from '@/components/field'
import { FormModal } from '@/components/form-modal'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { api } from '@/lib/api'
import { passwordRules } from '@/lib/password'
import type { Account, Role } from '@/lib/types'
import { useSave } from '@/lib/use-save'

function Passwords({
  value,
  confirm,
  personal,
  onChange,
}: {
  value: string
  confirm: string
  personal: string[]
  onChange: (value: string, confirm: string) => void
}) {
  const [shown, setShown] = useState(false)
  const missing = passwordRules(value, personal).filter((rule) => !rule.met)
  const type = shown ? 'text' : 'password'
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="First password">
          {(id) => (
            <Input id={id} type={type} autoComplete="new-password" maxLength={200} value={value} onChange={(e) => onChange(e.target.value, confirm)} />
          )}
        </Field>
        <Field label="Repeat it">
          {(id) => (
            <Input id={id} type={type} autoComplete="new-password" maxLength={200} value={confirm} aria-invalid={confirm !== '' && confirm !== value} onChange={(e) => onChange(value, e.target.value)} />
          )}
        </Field>
      </div>
      <p className="text-[13px] text-muted-foreground">
        {value && missing.length > 0 ? `Still needed: ${missing.map((rule) => rule.label).join(', ')}. ` : ''}
        Hand it over in person. The officer has to choose their own at the first sign-in.
      </p>
      <Check checked={shown} onChange={setShown} label="Show passwords" />
    </>
  )
}

const passwordReady = (value: string, confirm: string, personal: string[]) =>
  value === confirm && passwordRules(value, personal).every((rule) => rule.met)

/** Creates an account, or changes the name, role and facilities of one. */
export function AccountModal({ account, roles, onClose }: { account?: Account; roles: Role[]; onClose: () => void }) {
  const save = useSave()
  const facilities = useQuery({ queryKey: ['facilities'], queryFn: api.facilities })
  const [username, setUsername] = useState('')
  const [name, setName] = useState(account?.full_name ?? '')
  const [role, setRole] = useState(account?.role ?? 'officer')
  const [everywhere, setEverywhere] = useState(account?.all_facilities ?? false)
  const [places, setPlaces] = useState(account?.facility_codes ?? [])
  const [password, setPassword] = useState({ value: '', confirm: '' })
  const isAdmin = role === 'administrator'
  const chosen = roles.find((item) => item.name === role)
  const body = {
    full_name: name.trim(),
    role,
    // An administrator sets the facilities up, so the role always covers all of them.
    all_facilities: everywhere || isAdmin,
    facility_codes: everywhere || isAdmin ? [] : places,
  }
  const personal = [username, ...name.split(' ')]
  return (
    <FormModal
      title={account ? `Edit ${account.full_name}` : 'Create an account'}
      description={
        account
          ? 'A new role or facility signs the person out, and applies at the next sign-in.'
          : 'One account for each person. Accounts are never deleted, only switched off.'
      }
      submitLabel={account ? 'Save changes' : 'Create account'}
      ready={
        body.full_name.length >= 2 &&
        (body.all_facilities || places.length > 0) &&
        (Boolean(account) ||
          (/^[a-z0-9][a-z0-9._-]{2,63}$/i.test(username.trim()) &&
            passwordReady(password.value, password.confirm, personal)))
      }
      onClose={onClose}
      onSubmit={() =>
        save(
          account
            ? api.changeAccount(account.id, body)
            : api.createAccount({
                ...body,
                username: username.trim(),
                password: password.value,
                confirm_password: password.confirm,
              }),
        )
      }
    >
      {!account && (
        <Field label="Username" hint="At least 3 letters or numbers, also with . _ and -">
          {(id) => <Input id={id} value={username} autoComplete="off" maxLength={64} onChange={(e) => setUsername(e.target.value)} />}
        </Field>
      )}
      <Field label="Full name">
        {(id) => <Input id={id} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />}
      </Field>
      <div>
        <p className="mb-1.5 font-medium">Role</p>
        <Select
          label="Role"
          value={role}
          options={roles.map((item) => ({ value: item.name, label: item.label }))}
          onValueChange={setRole}
          className="w-full"
        />
        <p className="mt-1 text-[13px] text-muted-foreground">{chosen?.description}</p>
      </div>
      {!isAdmin && (
        <fieldset className="space-y-2">
          <legend className="mb-1.5 font-medium">Facilities</legend>
          <Check checked={everywhere} onChange={setEverywhere} label="All facilities" hint="Also those added later" />
          {!everywhere &&
            facilities.data?.map((item) => (
              <Check
                key={item.code}
                checked={places.includes(item.code)}
                onChange={(on) => setPlaces(on ? [...places, item.code] : places.filter((code) => code !== item.code))}
                label={item.name}
              />
            ))}
        </fieldset>
      )}
      {!account && (
        <Passwords
          {...password}
          personal={personal}
          onChange={(value, confirm) => setPassword({ value, confirm })}
        />
      )}
    </FormModal>
  )
}

export function SetPasswordModal({ account, onClose }: { account: Account; onClose: () => void }) {
  const save = useSave()
  const [password, setPassword] = useState({ value: '', confirm: '' })
  const personal = [account.username, ...account.full_name.split(' ')]
  return (
    <FormModal
      title={`New password for ${account.full_name}`}
      description="For somebody who forgot theirs. It signs them out everywhere."
      submitLabel="Set password"
      ready={passwordReady(password.value, password.confirm, personal)}
      onClose={onClose}
      onSubmit={() => save(api.setAccountPassword(account.id, password.value, password.confirm))}
    >
      <Passwords {...password} personal={personal} onChange={(value, confirm) => setPassword({ value, confirm })} />
    </FormModal>
  )
}

export function ActiveModal({ account, onClose }: { account: Account; onClose: () => void }) {
  const save = useSave()
  return (
    <FormModal
      title={account.is_active ? `Switch off ${account.full_name}?` : `Switch ${account.full_name} on again?`}
      description={
        account.is_active
          ? `They are signed out at once and cannot sign in.${account.open_alerts ? ` ${account.open_alerts} open alerts stay assigned to them until a superintendent assigns them to somebody else.` : ''} Their history is kept.`
          : 'They can sign in again with the same password, role and facilities.'
      }
      submitLabel={account.is_active ? 'Switch off' : 'Switch on'}
      onClose={onClose}
      onSubmit={() => save(api.setAccountActive(account.id, !account.is_active))}
    />
  )
}
