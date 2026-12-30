import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Camera, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Avatar } from '@/components/avatar'
import { ErrorState } from '@/components/feedback'
import { Field } from '@/components/field'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { PasswordCard } from '@/features/auth/password-card'
import { ME_KEY } from '@/features/auth/use-auth'
import { api, errorMessage } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { squarePhoto } from '@/lib/photo'
import type { Profile, ProfileDetails } from '@/lib/types'

const PROFILE_KEY = ['profile'] as const

/** Shows the change everywhere at once, also in the top bar. */
function useSaved() {
  const client = useQueryClient()
  return (profile: Profile) => {
    client.setQueryData(PROFILE_KEY, profile)
    client.setQueryData(ME_KEY, profile)
    // Other screens show officers by name.
    client.invalidateQueries({
      predicate: ({ queryKey }) => queryKey[0] !== ME_KEY[0] && queryKey[0] !== PROFILE_KEY[0],
    })
  }
}

export default function ProfilePage() {
  const { data, error, refetch } = useQuery({ queryKey: PROFILE_KEY, queryFn: api.profile })
  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">My profile</h1>
        <p className="text-muted-foreground">Your photo and details. Changes are noted in the audit trail.</p>
      </div>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : data ? (
        <>
          <Photo profile={data} />
          <Details profile={data} />
          <PasswordCard user={data} />
          <Account profile={data} />
        </>
      ) : (
        <Skeleton className="h-96" />
      )}
    </div>
  )
}

function Photo({ profile }: { profile: Profile }) {
  const saved = useSaved()
  const input = useRef<HTMLInputElement>(null)
  const [chosen, setChosen] = useState<{ photo: Blob; url: string } | null>(null)
  const [problem, setProblem] = useState('')
  useEffect(() => () => void (chosen && URL.revokeObjectURL(chosen.url)), [chosen])

  const save = useMutation({
    mutationFn: (photo: Blob) => api.savePhoto(photo),
    onSuccess: (latest) => {
      saved(latest)
      setChosen(null)
    },
  })
  const remove = useMutation({ mutationFn: api.removePhoto, onSuccess: saved })
  const busy = save.isPending || remove.isPending
  const failed = problem || (save.error || remove.error ? errorMessage(save.error ?? remove.error) : '')

  const choose = async (file: File) => {
    setProblem('')
    save.reset()
    remove.reset()
    try {
      const photo = await squarePhoto(file)
      setChosen({ photo, url: URL.createObjectURL(photo) })
    } catch {
      setProblem('This file cannot be opened as a photo. Choose a JPG, PNG or WebP picture.')
    }
  }

  return (
    <Card className="flex flex-wrap items-center gap-x-5 gap-y-4 p-5">
      <Avatar user={profile} preview={chosen?.url} className="size-24 text-3xl" />
      <div className="min-w-0 flex-1 basis-60">
        <h2 className="truncate text-lg font-semibold">{profile.full_name}</h2>
        <p className="text-muted-foreground">
          {[profile.designation, profile.role_label].filter(Boolean).join(', ')}
        </p>
        <input
          ref={input}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          aria-label="Profile photo"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0]
            event.target.value = '' // so the same file can be chosen again
            if (file) choose(file)
          }}
        />
        <div className="mt-3 flex flex-wrap gap-2">
          {chosen ? (
            <>
              <Button size="sm" disabled={busy} onClick={() => save.mutate(chosen.photo)}>
                {save.isPending ? 'Saving' : 'Save photo'}
              </Button>
              <Button size="sm" variant="outline" disabled={busy} onClick={() => setChosen(null)}>
                Cancel
              </Button>
            </>
          ) : (
            <>
              <Button size="sm" variant="outline" disabled={busy} onClick={() => input.current?.click()}>
                <Camera /> {profile.photo_changed_at ? 'Change photo' : 'Add photo'}
              </Button>
              {profile.photo_changed_at && (
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => remove.mutate()}>
                  <Trash2 /> {remove.isPending ? 'Removing' : 'Remove photo'}
                </Button>
              )}
            </>
          )}
        </div>
        <p className="mt-2 text-[13px] text-muted-foreground">
          {chosen ? 'This is how it will look. It is not saved yet.' : 'JPG, PNG or WebP. The middle of the picture is used.'}
        </p>
        {failed && (
          <p role="alert" className="mt-1 text-destructive">
            {failed}
          </p>
        )}
      </div>
    </Card>
  )
}

function Details({ profile }: { profile: Profile }) {
  const saved = useSaved()
  const [form, setForm] = useState<ProfileDetails>({
    full_name: profile.full_name,
    designation: profile.designation,
    email: profile.email,
    phone: profile.phone,
  })
  const save = useMutation({
    mutationFn: () => api.saveProfile(form),
    onSuccess: (latest) => {
      saved(latest)
      const { full_name, designation, email, phone } = latest
      setForm({ full_name, designation, email, phone })
    },
  })
  const changed = (Object.keys(form) as (keyof ProfileDetails)[]).some(
    (name) => form[name] !== profile[name],
  )
  const field = (name: keyof ProfileDetails) => ({
    value: form[name],
    onChange: (event: { target: { value: string } }) => {
      setForm({ ...form, [name]: event.target.value })
      save.reset()
    },
  })
  return (
    <Card>
      <CardHeader title="Details" />
      <form
        className="space-y-4 px-5 pb-5"
        onSubmit={(event) => {
          event.preventDefault()
          if (changed && !save.isPending) save.mutate()
        }}
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name" hint="Shown to other officers and in the history">
            {(id) => <Input id={id} required maxLength={120} autoComplete="name" {...field('full_name')} />}
          </Field>
          <Field label="Designation" hint="For example Assistant Superintendent">
            {(id) => (
              <Input id={id} maxLength={120} autoComplete="organization-title" {...field('designation')} />
            )}
          </Field>
          <Field label="Email">
            {(id) => <Input id={id} type="email" maxLength={200} autoComplete="email" {...field('email')} />}
          </Field>
          <Field label="Phone">
            {(id) => <Input id={id} type="tel" maxLength={30} autoComplete="tel" {...field('phone')} />}
          </Field>
        </div>
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={!changed || save.isPending}>
            {save.isPending ? 'Saving' : 'Save details'}
          </Button>
          {save.isSuccess && !changed && <p role="status">Details saved</p>}
        </div>
        {save.error && (
          <p role="alert" className="text-destructive">
            {errorMessage(save.error)}
          </p>
        )}
      </form>
    </Card>
  )
}

function Account({ profile }: { profile: Profile }) {
  const facts: [string, string][] = [
    ['Username', profile.username],
    ['Role', profile.role_label],
    ['Last sign-in', profile.last_login_at ? formatDateTime(profile.last_login_at) : 'Never'],
    ['Account created', formatDateTime(profile.created_at)],
  ]
  return (
    <Card>
      <CardHeader title="Account" description="Username and role cannot be changed here" />
      <dl className="grid gap-y-2 px-5 pb-5 sm:grid-cols-[9rem_1fr]">
        {facts.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-muted-foreground">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}
