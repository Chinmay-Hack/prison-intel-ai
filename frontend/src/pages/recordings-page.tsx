import { RecordingsTable } from '@/features/recordings/recordings-table'
import { UploadCard } from '@/features/recordings/upload-card'
import { Select } from '@/components/ui/select'
import { oneOf, pageFrom, useUrlParams } from '@/lib/url-params'

const STATUSES = ['completed', 'processing', 'queued', 'failed'] as const
const STATUS_OPTIONS = [
  { value: 'all', label: 'All recordings' },
  { value: 'completed', label: 'Transcribed' },
  { value: 'processing', label: 'Processing' },
  { value: 'queued', label: 'Waiting' },
  { value: 'failed', label: 'Failed' },
] as const

export default function RecordingsPage() {
  const [search, update] = useUrlParams()
  const status = oneOf(search.get('status'), STATUSES)
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">Recorded Audio</h1>
        <p className="text-muted-foreground">
          Turn an authorized recording into a timestamped transcript and a contextual analysis.
        </p>
      </div>
      <UploadCard />
      <RecordingsTable
        title="Recordings"
        query={{ status, page: pageFrom(search), page_size: 10 }}
        onPage={(page) => update({ page: String(page) })}
        empty="No recordings here yet."
        action={
          <Select
            label="Show recordings"
            value={status ?? 'all'}
            options={STATUS_OPTIONS}
            onValueChange={(value) => update({ status: value === 'all' ? undefined : value })}
            className="w-44"
          />
        }
      />
    </div>
  )
}
