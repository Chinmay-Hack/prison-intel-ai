import { Plus, X } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { type ComponentProps, useState } from 'react'
import { Check, Field } from '@/components/field'
import { FormModal } from '@/components/form-modal'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { api } from '@/lib/api'
import { plural } from '@/lib/format'
import { AUDIO_SOURCE_LABEL, LAYOUT_LABEL } from '@/lib/labels'
import type { AudioSource, ChannelLayout, Telephone } from '@/lib/types'
import { useSave } from '@/lib/use-save'

const STATION_ID = /^[A-Z0-9][A-Z0-9-]{1,31}$/
/** The server takes this many in one step. */
const MOST = 200
const BLANK = { name: '', prison: '', block: '', location: '', description: '' }

function Text({
  label,
  hint,
  ...input
}: { label: string; hint?: string } & Omit<ComponentProps<typeof Input>, 'id'>) {
  return (
    <Field label={label} hint={hint}>
      {(id) => <Input id={id} maxLength={120} {...input} />}
    </Field>
  )
}

function FacilityInput(input: Omit<ComponentProps<typeof Input>, 'id'>) {
  const { data } = useQuery({ queryKey: ['facilities'], queryFn: api.facilities })
  return (
    <Field label="Prison or facility" hint="A new name registers a new facility">
      {(id) => (
        <>
          <Input id={id} maxLength={120} list={`${id}-names`} {...input} />
          <datalist id={`${id}-names`}>
            {data?.map((facility) => (
              <option key={facility.code} value={facility.name} />
            ))}
          </datalist>
        </>
      )}
    </Field>
  )
}

const options = <T extends string>(labels: Record<T, string>) =>
  (Object.keys(labels) as T[]).map((value) => ({ value, label: labels[value] }))

function AudioFields({
  source,
  layout,
  onChange,
}: {
  source: AudioSource
  layout: ChannelLayout | null
  onChange: (changes: { audio_source?: AudioSource; channel_layout?: ChannelLayout }) => void
}) {
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <p className="mb-1.5 font-medium">Audio source</p>
          <Select
            label="Audio source"
            value={source}
            options={options(AUDIO_SOURCE_LABEL)}
            onValueChange={(audio_source) => onChange({ audio_source })}
            className="w-full overflow-hidden"
          />
        </div>
        <div>
          <p className="mb-1.5 font-medium">Channels</p>
          <Select
            label="Channels"
            value={layout ?? 'mixed'}
            options={options(LAYOUT_LABEL)}
            onValueChange={(channel_layout) => onChange({ channel_layout })}
            className="w-full overflow-hidden"
          />
        </div>
      </div>
      {source !== 'simulated' && (
        <p role="status" className="text-[13px] text-muted-foreground">
          This only notes what is planned. No such connection exists in this prototype, so no call
          can start on this telephone until it uses the simulated feed.
        </p>
      )}
    </>
  )
}

/** Two stations next to each other are usually numbered on: A-01, A-02. */
function next(value: string): string {
  const [, start, digits] = /^(.*?)(\d+)$/.exec(value) ?? []
  return digits ? start + String(Number(digits) + 1).padStart(digits.length, '0') : ''
}

interface Row {
  id: number
  code: string
  station_number: string
  name: string
  location: string
}

/** One telephone, several typed in, or a numbered series. All are saved together or not at all. */
export function AddTelephonesModal({
  onClose,
  prison = '',
}: {
  onClose: () => void
  prison?: string
}) {
  const save = useSave()
  const [shared, setShared] = useState({ prison, block: '', reference: '' })
  const [authorized, setAuthorized] = useState(true)
  const [connected, setConnected] = useState(true)
  const [demo, setDemo] = useState(true)
  const [audio, setAudio] = useState<{ audio_source: AudioSource; channel_layout: ChannelLayout }>({
    audio_source: 'simulated',
    channel_layout: 'prison_first',
  })
  const [rows, setRows] = useState<Row[]>([
    { id: 0, code: '', station_number: '', name: '', location: '' },
  ])
  const [count, setCount] = useState('10')

  const change = (id: number, changes: Partial<Row>) =>
    setRows((all) => all.map((row) => (row.id === id ? { ...row, ...changes } : row)))
  const follow = (row: Row): Row => ({
    ...row,
    id: row.id + 1,
    code: next(row.code),
    station_number: next(row.station_number),
    name: next(row.name),
  })
  function extend(number: number) {
    setRows((all) => {
      const more = [...all]
      while (more.length < Math.min(MOST, all.length + number)) more.push(follow(more.at(-1)!))
      return more
    })
  }

  const codes = rows.map((row) => row.code.trim().toUpperCase())
  const repeated = codes.find((code, i) => code && codes.indexOf(code) !== i)
  const wrong = codes.find((code) => code && !STATION_ID.test(code))
  const ready =
    Boolean(shared.prison.trim() && shared.block.trim()) &&
    (!authorized || shared.reference.trim().length >= 3) &&
    rows.every((row) => row.station_number.trim()) &&
    !repeated &&
    !wrong
  const more = Math.min(MOST - rows.length, Math.max(0, Math.floor(Number(count)) || 0))

  return (
    <FormModal
      title="Add telephones"
      description="A station ID names a telephone, never a person. Leave it empty and the next free one is given. It cannot be changed later."
      submitLabel={`Add ${plural(rows.length, 'telephone')}`}
      ready={ready}
      onClose={onClose}
      onSubmit={() =>
        save(
          api.addTelephones(
            rows.map((row, i) => ({
              code: codes[i] || null,
              ...audio,
              name: row.name.trim() || `${shared.block.trim()} telephone ${row.station_number.trim()}`,
              prison: shared.prison.trim(),
              block: shared.block.trim(),
              station_number: row.station_number.trim(),
              location: row.location.trim(),
              description: '',
              feed_connected: connected,
              monitoring_authorized: authorized,
              authorization_reference: authorized ? shared.reference.trim() : '',
              is_demo: demo,
            })),
          ),
        )
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <FacilityInput
          required
          value={shared.prison}
          onChange={(event) => setShared({ ...shared, prison: event.target.value })}
        />
        <Text
          label="Block or section"
          required
          maxLength={80}
          placeholder="For example Block A"
          value={shared.block}
          onChange={(event) => setShared({ ...shared, block: event.target.value })}
        />
      </div>
      <ul className="max-h-64 space-y-3 overflow-y-auto pr-1">
        {rows.map((row, i) => (
          <li key={row.id} className="grid grid-cols-[1fr_1fr_2rem] gap-2 sm:grid-cols-[1.1fr_0.8fr_1.3fr_1.3fr_2rem]">
            {(
              [
                ['code', 'Station ID', 'ID, or automatic', 32],
                ['station_number', 'Number', 'A-03', 20],
                ['name', 'Name', 'Optional name', 120],
                ['location', 'Location', 'Where it hangs', 160],
              ] as const
            ).map(([key, label, placeholder, maxLength]) => (
              <Input
                key={key}
                aria-label={`${label} of telephone ${i + 1}`}
                placeholder={placeholder}
                maxLength={maxLength}
                value={row[key]}
                onChange={(event) => change(row.id, { [key]: event.target.value })}
                className={key === 'code' ? 'font-mono uppercase placeholder:normal-case' : ''}
              />
            ))}
            {rows.length > 1 && (
              <button
                type="button"
                aria-label={`Remove telephone ${i + 1}`}
                onClick={() => setRows((all) => all.filter((other) => other.id !== row.id))}
                className="col-start-3 row-start-1 grid size-8 place-items-center self-center rounded-md text-muted-foreground hover:bg-accent sm:col-start-5"
              >
                <X className="size-4" />
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" size="sm" variant="outline" onClick={() => extend(1)}>
          <Plus /> Another telephone
        </Button>
        <span className="text-muted-foreground">or continue the numbering for</span>
        <Input
          type="number"
          aria-label="How many more telephones"
          min={1}
          max={MOST - 1}
          value={count}
          onChange={(event) => setCount(event.target.value)}
          className="h-8 w-18"
        />
        <Button type="button" size="sm" variant="outline" disabled={!more} onClick={() => extend(more)}>
          more
        </Button>
      </div>
      {(repeated || wrong) && (
        <p role="alert" className="text-destructive">
          {repeated
            ? `${repeated} appears twice in this list.`
            : `${wrong} is not a valid station ID. Use letters, digits and hyphens.`}
        </p>
      )}
      <AudioFields
        source={audio.audio_source}
        layout={audio.channel_layout}
        onChange={(changes) => setAudio({ ...audio, ...changes })}
      />
      <div className="space-y-2.5 border-t pt-4">
        <Check
          checked={authorized}
          onChange={setAuthorized}
          label="Monitoring of these telephones is authorized"
        />
        {authorized && (
          <Text
            label="Authorization reference"
            hint="The order or approval that permits monitoring"
            placeholder="For example DEMO-AUTHORIZATION"
            value={shared.reference}
            onChange={(event) => setShared({ ...shared, reference: event.target.value })}
          />
        )}
        <Check
          checked={connected}
          onChange={setConnected}
          label="Connect a simulated audio feed"
          hint="This prototype has no link to a real telephone line."
        />
        <Check
          checked={demo}
          onChange={setDemo}
          label="These are fictional demonstration telephones"
          hint="Only noted in the database. No label is shown on screen."
        />
      </div>
    </FormModal>
  )
}

export function EditTelephoneModal({
  telephone,
  onClose,
}: {
  telephone: Telephone
  onClose: () => void
}) {
  const save = useSave()
  const [fields, setFields] = useState(() => ({
    ...BLANK,
    ...Object.fromEntries(Object.keys(BLANK).map((key) => [key, telephone[key as keyof typeof BLANK]])),
    station_number: telephone.station_number,
    audio_source: telephone.audio_source,
    channel_layout: telephone.channel_layout,
    monitoring_authorized: telephone.monitoring_authorized,
    authorization_reference: telephone.authorization_reference,
  }))
  const changes = Object.fromEntries(
    Object.entries(fields).filter(([key, value]) => value !== telephone[key as keyof typeof fields]),
  )
  const input = (key: 'name' | 'prison' | 'block' | 'station_number' | 'location' | 'description', maxLength: number) => ({
    value: fields[key],
    maxLength,
    onChange: (event: { target: { value: string } }) =>
      setFields({ ...fields, [key]: event.target.value }),
  })
  return (
    <FormModal
      title={`Edit ${telephone.code}`}
      description="The station ID stays the same, so its call history stays with it."
      submitLabel="Save changes"
      ready={
        Object.keys(changes).length > 0 &&
        [fields.name, fields.prison, fields.block, fields.station_number].every((v) => v.trim()) &&
        (!fields.monitoring_authorized || fields.authorization_reference.trim().length >= 3)
      }
      onClose={onClose}
      onSubmit={() => save(api.changeTelephone(telephone.code, changes))}
    >
      <Text label="Name" {...input('name', 120)} />
      <div className="grid gap-4 sm:grid-cols-2">
        <FacilityInput {...input('prison', 120)} />
        <Text label="Block or section" {...input('block', 80)} />
        <Text label="Station number" {...input('station_number', 20)} />
        <Text label="Physical location" {...input('location', 160)} />
      </div>
      <Text label="Description" {...input('description', 1000)} />
      <AudioFields
        source={fields.audio_source}
        layout={fields.channel_layout}
        onChange={(changes) => setFields({ ...fields, ...changes })}
      />
      <Check
        checked={fields.monitoring_authorized}
        onChange={(monitoring_authorized) => setFields({ ...fields, monitoring_authorized })}
        label="Monitoring is authorized"
      />
      {fields.monitoring_authorized && (
        <Text
          label="Authorization reference"
          value={fields.authorization_reference}
          onChange={(event) =>
            setFields({ ...fields, authorization_reference: event.target.value })
          }
        />
      )}
    </FormModal>
  )
}

export function NewNumberModal({ telephone, onClose }: { telephone: Telephone; onClose: () => void }) {
  const save = useSave()
  return (
    <FormModal
      title={`New access number for ${telephone.code}`}
      description="The old number is replaced at once. Calls are not affected: phones join them with a QR code."
      submitLabel="Give a new number"
      onClose={onClose}
      onSubmit={() => save(api.renewAccessNumber(telephone.code))}
    />
  )
}
