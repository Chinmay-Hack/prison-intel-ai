import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CircleCheck, FileAudio, TriangleAlert, Upload, X } from 'lucide-react'
import { type DragEvent, type FormEvent, useRef, useState } from 'react'
import { Field } from '@/components/field'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select } from '@/components/ui/select'
import { useTelephones } from '@/features/telephones/places'
import { api, errorMessage } from '@/lib/api'
import { formatSize, list, plural } from '@/lib/format'
import { LAYOUT_LABEL, languageLabel } from '@/lib/labels'
import type { ChannelLayout, LanguageCode } from '@/lib/types'
import { cn } from '@/lib/utils'

interface Item {
  id: string
  file: File
  title: string
  state: 'waiting' | 'uploading' | 'done' | 'failed'
  progress: number
  message?: string
}

const LANGUAGE_OPTIONS = [
  { value: 'auto', label: 'Detect automatically' },
  ...(['kn', 'en', 'hi'] as const).map((code) => ({ value: code, label: languageLabel(code) })),
] as const

const NONE = 'none'
const LAYOUT_OPTIONS = [
  { value: NONE, label: 'Not known' },
  ...(['prison_first', 'visitor_first', 'mixed'] as const).map((value) => ({
    value,
    label: LAYOUT_LABEL[value],
  })),
] as const

const titleFrom = (filename: string) => {
  const name = filename.replace(/\.[^.]+$/, '').replace(/[-_]+/g, ' ').trim()
  return name.charAt(0).toUpperCase() + name.slice(1)
}

export function UploadCard() {
  const client = useQueryClient()
  const { data: rules } = useQuery({
    queryKey: ['upload-rules'],
    queryFn: api.uploadRules,
    staleTime: Infinity,
  })
  const picker = useRef<HTMLInputElement>(null)
  const [items, setItems] = useState<Item[]>([])
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(false)
  const phones = useTelephones()
  const [telephone, setTelephone] = useState(NONE)
  const [location, setLocation] = useState('')
  const [language, setLanguage] = useState<LanguageCode | 'auto'>('auto')
  const [layout, setLayout] = useState<ChannelLayout | typeof NONE>(NONE)
  const [reference, setReference] = useState('')
  const [isDemo, setIsDemo] = useState(true)

  const waiting = items.filter((item) => item.state !== 'done')
  const ready = waiting.filter((item) => item.message === undefined || item.state === 'failed')

  function add(files: Iterable<File>) {
    const added = Array.from(files, (file): Item => {
      const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
      // The server checks the content again. This only saves a pointless upload.
      const message =
        rules && !rules.extensions.includes(extension)
          ? 'Not a supported audio format'
          : rules && file.size > rules.max_mb * 1024 ** 2
            ? `Larger than ${rules.max_mb} MB`
            : undefined
      return {
        id: crypto.randomUUID(),
        file,
        title: titleFrom(file.name),
        state: 'waiting',
        progress: 0,
        message,
      }
    })
    setItems((current) => [...current.filter((item) => item.state !== 'done'), ...added])
  }

  const change = (id: string, next: Partial<Item>) =>
    setItems((current) => current.map((item) => (item.id === id ? { ...item, ...next } : item)))

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    for (const item of ready) {
      change(item.id, { state: 'uploading', progress: 0, message: undefined })
      try {
        const recording = await api.upload(
          {
            file: item.file,
            title: item.title,
            telephone_code: telephone === NONE ? '' : telephone,
            location,
            language,
            channel_layout: layout === NONE ? '' : layout,
            authorization_reference: reference,
            is_demo: isDemo,
          },
          (progress) => change(item.id, { progress }),
        )
        change(item.id, { state: 'done', progress: 1, message: `Saved as ${recording.code}` })
        client.invalidateQueries({ queryKey: ['recordings'] })
      } catch (error) {
        change(item.id, { state: 'failed', message: errorMessage(error) })
      }
    }
    setBusy(false)
  }

  function drop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    if (!busy) add(event.dataTransfer.files)
  }

  return (
    <Card>
      <CardHeader
        title="Upload recordings"
        description="Only upload audio you are authorized to use. Audio and transcripts are processed on this computer."
      />
      <form onSubmit={submit} className="grid gap-6 px-5 pb-5 lg:grid-cols-[1fr_340px]">
        <div className="min-w-0 space-y-3">
          <div
            onDragOver={(event) => {
              event.preventDefault()
              setDragging(true)
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={drop}
            className={cn(
              'grid place-items-center gap-2 rounded-md border border-dashed border-navy-300 bg-background px-6 text-center transition-colors',
              items.length ? 'py-5' : 'min-h-56 content-center',
              dragging && 'border-primary bg-low-soft',
            )}
          >
            <Upload aria-hidden className="size-5 text-primary" />
            <p className="font-medium">Drop audio files here</p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => picker.current?.click()}
            >
              Choose files
            </Button>
            {rules && (
              <p className="text-[13px] text-muted-foreground">
                {rules.extensions.map((extension) => extension.toUpperCase()).join(', ')}. Up to{' '}
                {rules.max_mb} MB and {rules.max_minutes} minutes each.
              </p>
            )}
            <input
              ref={picker}
              type="file"
              multiple
              hidden
              aria-label="Audio files"
              accept={rules?.extensions.map((extension) => `.${extension}`).join(',')}
              onChange={(event) => {
                add(event.target.files ?? [])
                event.target.value = '' // so the same file can be chosen again
              }}
            />
          </div>
          {items.length > 0 && (
            <ul className="space-y-2">
              {items.map((item) => (
                <FileRow
                  key={item.id}
                  item={item}
                  locked={busy}
                  onTitle={(title) => change(item.id, { title })}
                  onRemove={() => setItems((all) => all.filter((other) => other.id !== item.id))}
                />
              ))}
            </ul>
          )}
        </div>

        <fieldset disabled={busy} className="min-w-0 space-y-4">
          <legend className="sr-only">Details for these recordings</legend>
          <Field label="Authorization reference" hint="The order or approval that permits this use">
            {(id) => (
              <Input
                id={id}
                required
                minLength={3}
                maxLength={120}
                value={reference}
                placeholder="For example DEMO-AUTHORIZATION"
                onChange={(event) => setReference(event.target.value)}
              />
            )}
          </Field>
          <div>
            <p className="mb-1.5 font-medium">Telephone</p>
            <Select
              label="Telephone"
              value={telephone}
              options={[
                { value: NONE, label: 'Not from a registered telephone' },
                ...(phones.data?.items ?? []).map((phone) => ({
                  value: phone.code,
                  label: list(phone.code, phone.block, phone.name),
                })),
              ]}
              onValueChange={setTelephone}
              className="w-full overflow-hidden"
            />
          </div>
          <Field
            label="Location (optional)"
            hint={telephone === NONE ? undefined : 'Left empty, the telephone gives the location'}
          >
            {(id) => (
              <Input
                id={id}
                maxLength={120}
                value={location}
                placeholder="For example Call booth 2"
                onChange={(event) => setLocation(event.target.value)}
              />
            )}
          </Field>
          <div>
            <p className="mb-1.5 font-medium">Spoken language</p>
            <Select
              label="Spoken language"
              value={language}
              options={LANGUAGE_OPTIONS}
              onValueChange={setLanguage}
              className="w-full"
            />
          </div>
          <div>
            <p className="mb-1.5 font-medium">Who is on which channel</p>
            <Select
              label="Who is on which channel"
              value={layout}
              options={LAYOUT_OPTIONS}
              onValueChange={setLayout}
              className="w-full overflow-hidden"
            />
          </div>
          <label className="flex items-start gap-2.5">
            <input
              type="checkbox"
              checked={isDemo}
              onChange={(event) => setIsDemo(event.target.checked)}
              className="mt-0.5 size-4 accent-primary"
            />
            <span>
              This is fictional test audio
              <span className="block text-[13px] text-muted-foreground">
                It is noted in the exported files.
              </span>
            </span>
          </label>
          <Button type="submit" className="w-full" disabled={busy || ready.length === 0}>
            <Upload />
            {busy
              ? 'Uploading'
              : ready.length
                ? `Upload ${plural(ready.length, 'recording')}`
                : 'Choose a file first'}
          </Button>
        </fieldset>
      </form>
    </Card>
  )
}

function FileRow({
  item,
  locked,
  onTitle,
  onRemove,
}: {
  item: Item
  locked: boolean
  onTitle: (title: string) => void
  onRemove: () => void
}) {
  const { file, title, state, progress, message } = item
  const problem = state === 'failed' || (state === 'waiting' && message !== undefined)
  const Icon = state === 'done' ? CircleCheck : problem ? TriangleAlert : FileAudio
  return (
    <li className="rounded-md border p-3">
      <div className="flex items-center gap-3">
        <Icon
          aria-hidden
          className={cn(
            'size-4 shrink-0 text-muted-foreground',
            state === 'done' && 'text-ok',
            problem && 'text-high',
          )}
        />
        <Input
          aria-label={`Title for ${file.name}`}
          value={title}
          required
          maxLength={200}
          disabled={locked || state === 'done'}
          onChange={(event) => onTitle(event.target.value)}
          className="h-8"
        />
        <button
          type="button"
          aria-label={`Remove ${file.name}`}
          disabled={locked}
          onClick={onRemove}
          className="grid size-8 shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground disabled:opacity-40"
        >
          <X className="size-4" />
        </button>
      </div>
      <p
        role={problem ? 'alert' : undefined}
        className={cn('mt-1.5 pl-7 text-[13px] text-muted-foreground', problem && 'text-destructive')}
      >
        {message ??
          (state === 'uploading'
            ? progress < 1
              ? `Uploading, ${Math.round(progress * 100)}%`
              : 'Checking the file'
            : `${file.name}, ${formatSize(file.size)}`)}
      </p>
      {state === 'uploading' && (
        <div aria-hidden className="mt-2 ml-7 h-1 overflow-hidden rounded-full bg-muted">
          <div
            className="h-full bg-primary transition-[width]"
            style={{ width: `${progress * 100}%` }}
          />
        </div>
      )}
    </li>
  )
}
