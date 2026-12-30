import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Check, Field } from '@/components/field'
import { ErrorState } from '@/components/feedback'
import { FormModal } from '@/components/form-modal'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { HealthCard } from '@/features/dashboard/health-card'
import { api, errorMessage } from '@/lib/api'
import { formatDateTime, plural } from '@/lib/format'
import { CATEGORY_LABEL, PRIORITY_LABEL } from '@/lib/labels'
import { type AppSettings, CATEGORIES, PRIORITIES, type SecurityLimits } from '@/lib/types'

const SHORTEST = 30
const LONGEST = 3650

export default function SettingsPage() {
  const { data, error, refetch } = useQuery({ queryKey: ['settings'], queryFn: api.settings })
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">Settings</h1>
        <p className="text-muted-foreground">Detection, sign-in and retention rules, and how the app is set up.</p>
      </div>
      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Card>
      ) : data ? (
        <div className="grid items-start gap-5 xl:grid-cols-2">
          <Retention key={data.retention.changed_at} policy={data.retention} />
          <div className="space-y-5">
            <SignIn key={JSON.stringify(data.security)} limits={data.security} />
            <Categories key={JSON.stringify(data.categories)} lowest={data.categories} />
          </div>
          <Setup settings={data} />
          <HealthCard />
        </div>
      ) : (
        <Skeleton className="h-96" />
      )}
    </div>
  )
}

function Retention({ policy }: { policy: AppSettings['retention'] }) {
  const client = useQueryClient()
  const [enabled, setEnabled] = useState(policy.enabled)
  const [text, setText] = useState(String(policy.days))
  const [confirming, setConfirming] = useState(false)
  const days = Number(text)
  const valid = Number.isInteger(days) && days >= SHORTEST && days <= LONGEST
  const preview = useQuery({
    queryKey: ['retention-preview', days],
    queryFn: () => api.retentionPreview(days),
    enabled: valid,
  })
  const save = async () => client.setQueryData(['settings'], await api.setRetention(enabled, days))
  const change = useMutation({ mutationFn: save })
  const run = useMutation({
    mutationFn: api.runRetention,
    onSettled: () => client.invalidateQueries(),
  })
  const changed = enabled !== policy.enabled || days !== policy.days
  const due = preview.data?.due
  return (
    <Card>
      <CardHeader
        title="Automatic deletion"
        description={
          policy.changed_at
            ? `Last changed by ${policy.changed_by} on ${formatDateTime(policy.changed_at)}`
            : 'Never changed. Nothing is deleted automatically.'
        }
      />
      <form
        className="space-y-4 px-5 pb-5"
        onSubmit={(event) => {
          event.preventDefault()
          if (enabled) setConfirming(true)
          else change.mutate()
        }}
      >
        <Check
          checked={enabled}
          onChange={setEnabled}
          label="Delete old conversations automatically"
          hint="Checked every hour while the app runs."
        />
        <Field
          label="Keep conversations for this many days"
          hint={`Between ${SHORTEST} and ${LONGEST}`}
        >
          {(id) => (
            <Input
              id={id}
              type="number"
              min={SHORTEST}
              max={LONGEST}
              value={text}
              aria-invalid={!valid}
              onChange={(event) => setText(event.target.value)}
              className="w-32"
            />
          )}
        </Field>
        <p className="text-muted-foreground">
          Audio, transcript, analysis and quoted text are deleted for good. That the call took
          place, what officers decided and the audit trail are kept. Conversations with an open alert
          or incident are never deleted.
        </p>
        {valid && due !== undefined && (
          <p className="font-medium">This rule covers {plural(due, 'conversation')} right now.</p>
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" disabled={!valid || !changed || change.isPending}>
            Save
          </Button>
          {policy.enabled && !changed && (
            <Button type="button" variant="outline" disabled={run.isPending} onClick={() => run.mutate()}>
              {run.isPending ? 'Deleting' : 'Apply now'}
            </Button>
          )}
          {run.data && <p role="status">{plural(run.data.deleted, 'conversation')} deleted</p>}
        </div>
        {(change.error || run.error) && (
          <p role="alert" className="text-destructive">
            {errorMessage(change.error ?? run.error)}
          </p>
        )}
      </form>
      {confirming && (
        <FormModal
          title="Switch on automatic deletion?"
          description={`The content of ${due === undefined ? 'every conversation' : plural(due, 'conversation')} older than ${plural(days, 'day')} will be deleted within the hour. This cannot be undone.`}
          submitLabel="Save and delete automatically"
          onSubmit={save}
          onClose={() => setConfirming(false)}
        />
      )}
    </Card>
  )
}

const LIMITS: { name: keyof SecurityLimits; label: string; from: number; to: number }[] = [
  { name: 'session_hours', label: 'Hours until everybody has to sign in again', from: 1, to: 24 },
  { name: 'session_idle_minutes', label: 'Minutes without use until sign-out', from: 5, to: 480 },
  { name: 'max_failed_logins', label: 'Wrong passwords before an account is locked', from: 3, to: 10 },
  { name: 'lockout_minutes', label: 'Minutes an account stays locked', from: 1, to: 120 },
]

function SignIn({ limits }: { limits: SecurityLimits }) {
  const client = useQueryClient()
  const [form, setForm] = useState(
    Object.fromEntries(LIMITS.map(({ name }) => [name, String(limits[name])])) as Record<keyof SecurityLimits, string>,
  )
  const fits = ({ name, from, to }: (typeof LIMITS)[number]) =>
    Number.isInteger(Number(form[name])) && Number(form[name]) >= from && Number(form[name]) <= to
  const next = Object.fromEntries(LIMITS.map(({ name }) => [name, Number(form[name])])) as unknown as SecurityLimits
  const change = useMutation({
    mutationFn: async () => client.setQueryData(['settings'], await api.setSecurity(next)),
  })
  const changed = LIMITS.some(({ name }) => next[name] !== limits[name])
  return (
    <Card>
      <CardHeader title="Sign-in security" description="Applies to every account. Changes are in the audit trail." />
      <form
        className="space-y-4 px-5 pb-5"
        onSubmit={(event) => {
          event.preventDefault()
          change.mutate()
        }}
      >
        <div className="grid items-end gap-4 sm:grid-cols-2">
          {LIMITS.map((limit) => (
            <Field key={limit.name} label={limit.label} hint={`Between ${limit.from} and ${limit.to}`}>
              {(id) => (
                <Input
                  id={id}
                  type="number"
                  min={limit.from}
                  max={limit.to}
                  value={form[limit.name]}
                  aria-invalid={!fits(limit)}
                  onChange={(event) => setForm({ ...form, [limit.name]: event.target.value })}
                  className="w-32"
                />
              )}
            </Field>
          ))}
        </div>
        <Button type="submit" disabled={!changed || !LIMITS.every(fits) || change.isPending}>
          Save sign-in rules
        </Button>
        {change.error && (
          <p role="alert" className="text-destructive">
            {errorMessage(change.error)}
          </p>
        )}
      </form>
    </Card>
  )
}

const LOWEST = PRIORITIES.toReversed().map((value) => ({ value, label: PRIORITY_LABEL[value] }))

function Categories({ lowest }: { lowest: AppSettings['categories'] }) {
  const client = useQueryClient()
  const [form, setForm] = useState(lowest)
  const change = useMutation({
    mutationFn: async () => client.setQueryData(['settings'], await api.setCategories(form)),
  })
  const changed = CATEGORIES.some((name) => form[name] !== lowest[name])
  return (
    <Card>
      <CardHeader
        title="Detection categories"
        description="The lowest priority a new alert of each category gets. The analysis can still give a higher one. No category can be switched off."
      />
      <form
        className="space-y-4 px-5 pb-5"
        onSubmit={(event) => {
          event.preventDefault()
          change.mutate()
        }}
      >
        <ul className="space-y-2">
          {CATEGORIES.map((name) => (
            <li key={name} className="flex items-center justify-between gap-4">
              {CATEGORY_LABEL[name]}
              <Select
                label={`Lowest priority for ${CATEGORY_LABEL[name]}`}
                value={form[name]}
                options={LOWEST}
                onValueChange={(priority) => setForm({ ...form, [name]: priority })}
                className="w-34"
              />
            </li>
          ))}
        </ul>
        <Button type="submit" disabled={!changed || change.isPending}>
          Save priorities
        </Button>
        {change.error && (
          <p role="alert" className="text-destructive">
            {errorMessage(change.error)}
          </p>
        )}
      </form>
    </Card>
  )
}

function Setup({ settings: s }: { settings: AppSettings }) {
  const facts: [string, string][] = [
    ['Speech model', `Whisper ${s.speech_model}, on this computer`],
    [
      'Analysis model',
      s.analysis_model
        ? `${s.analysis_model}, ${s.analysis_is_local ? 'on this computer' : 'in the cloud'}`
        : 'Development rules, not AI',
    ],
    ['Stored data', `Audio and transcripts encrypted with ${s.encryption}`],
    ['Live calls', `Up to ${s.max_live_sessions} at once, ${s.max_live_minutes} minutes each`],
    ['Uploads', `Up to ${s.max_upload_mb} MB and ${s.max_audio_minutes} minutes`],
    ['Audio sources', 'Two phones that join with a link, uploaded files and prerecorded demonstrations. No prison or mobile line is connected.'],
  ]
  return (
    <Card>
      <CardHeader title="How the app is set up" description="Changed in backend/.env, then restart" />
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
