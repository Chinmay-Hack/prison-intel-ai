import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import { ErrorState } from '@/components/feedback'
import { FormModal } from '@/components/form-modal'
import { Modal } from '@/components/ui/modal'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { formatDuration, list, plural } from '@/lib/format'
import { LAYOUT_LABEL, languageLabel } from '@/lib/labels'
import type { LiveSources, Telephone } from '@/lib/types'
import { useSave } from '@/lib/use-save'
import { cn } from '@/lib/utils'

const RECORDING = 'recording'
const WHOLE = 'whole'

/** Choose what is played on this telephone. */
export function StartModal({ telephone, onClose }: { telephone: Telephone; onClose: () => void }) {
  const { data, error, refetch } = useQuery({ queryKey: ['live-sources'], queryFn: api.liveSources })
  if (data && (data.scenarios.length || data.recordings.length))
    return <Start telephone={telephone} sources={data} onClose={onClose} />
  return (
    <Modal
      title={`Play a recording on ${telephone.code}`}
      description="A stored conversation is played as if the call were happening now."
      onClose={onClose}
    >
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : data ? (
        <p className="mt-4">
          No audio is available. <Link to="/recordings" className="text-primary hover:underline">Upload a recording</Link>{' '}
          first, or create the demo scenarios with{' '}
          <code className="font-mono text-[13px]">python -m app.make_demo_audio</code>
        </p>
      ) : (
        <Skeleton className="mt-4 h-60" />
      )}
    </Modal>
  )
}

function Start({
  telephone,
  sources: { scenarios, recordings, max_sessions, max_minutes },
  onClose,
}: {
  telephone: Telephone
  sources: LiveSources
  onClose: () => void
}) {
  const save = useSave()
  const [choice, setChoice] = useState(scenarios[0]?.key ?? RECORDING)
  const [recording, setRecording] = useState(recordings[0]?.code ?? '')
  const [visitor, setVisitor] = useState(WHOLE)
  const names = recordings.map((item) => ({
    value: item.code,
    label: list(
      item.title,
      item.code,
      formatDuration(item.duration_seconds),
      item.channel_layout && LAYOUT_LABEL[item.channel_layout],
    ),
  }))
  return (
    <FormModal
      title={`Play a recording on ${telephone.code}`}
      description={`A stored conversation is played as if the call were happening now. Up to ${plural(max_sessions, 'call')} at once, ${plural(max_minutes, 'minute')} each.`}
      submitLabel="Play recording"
      onClose={onClose}
      onSubmit={() =>
        save(
          api.startLive({
            telephone_code: telephone.code,
            ...(choice === RECORDING
              ? {
                  recording_code: recording,
                  ...(visitor !== WHOLE && { visitor_recording_code: visitor }),
                }
              : { scenario: choice }),
          }),
        )
      }
    >
      <fieldset>
        <legend className="mb-2.5 flex flex-wrap items-center gap-2.5">
          The scenarios are fictional, with computer voices.
        </legend>
        <div className="grid max-h-[50vh] gap-2 overflow-y-auto p-0.5">
          {scenarios.map(({ key, title, shows, languages, two_channels, duration_seconds: seconds }) => (
            <Choice key={key} value={key} chosen={choice} onChoose={setChoice}>
              <span className="flex justify-between gap-3">
                <span className="font-semibold">
                  {key}. {title}
                </span>
                <span className="text-[13px] whitespace-nowrap text-muted-foreground">
                  {languages.map(languageLabel).join(' + ')}, <span className="font-mono">{formatDuration(seconds)}</span>
                </span>
              </span>
              <span className="mt-0.5 block text-muted-foreground">{shows}</span>
              <span className="block text-[13px] text-muted-foreground">
                {two_channels ? 'Each side on its own channel' : 'Both people on one mixed channel'}
              </span>
            </Choice>
          ))}
          {recordings.length > 0 && (
            <Choice value={RECORDING} chosen={choice} onChoose={setChoice}>
              <span className="font-semibold">An uploaded recording</span>
              <span className="mt-0.5 block text-muted-foreground">
                Any authorized audio file from Recorded Audio.
              </span>
            </Choice>
          )}
        </div>
      </fieldset>
      {choice === RECORDING && recordings.length > 0 && (
        <div className="space-y-3">
          <div>
            <p className="mb-1.5 font-medium">Whole call, or the prison side only</p>
            <Select
              label="Recording"
              value={recording}
              options={names}
              onValueChange={(next) => {
                setRecording(next)
                if (next === visitor) setVisitor(WHOLE)
              }}
              className="w-full overflow-hidden"
            />
          </div>
          <div>
            <p className="mb-1.5 font-medium">Outside caller</p>
            <Select
              label="Recording of the outside caller"
              value={visitor}
              options={[
                { value: WHOLE, label: 'In the same recording' },
                ...names.filter((item) => item.value !== recording),
              ]}
              onValueChange={setVisitor}
              className="w-full overflow-hidden"
            />
          </div>
        </div>
      )}
    </FormModal>
  )
}

function Choice({
  value,
  chosen,
  onChoose,
  children,
}: {
  value: string
  chosen: string
  onChoose: (value: string) => void
  children: ReactNode
}) {
  return (
    <label
      className={cn(
        'flex cursor-pointer items-start gap-3 rounded-md border px-4 py-3 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring',
        value === chosen ? 'border-primary bg-low-soft' : 'hover:bg-accent',
      )}
    >
      <input
        type="radio"
        name="source"
        value={value}
        checked={value === chosen}
        onChange={() => onChoose(value)}
        className="mt-1 size-4 shrink-0 accent-primary outline-none"
      />
      <span className="min-w-0 flex-1">{children}</span>
    </label>
  )
}
