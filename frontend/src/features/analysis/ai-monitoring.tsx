import { useQuery } from '@tanstack/react-query'
import { BrainCircuit } from 'lucide-react'
import { api } from '@/lib/api'
import type { Engine } from '@/lib/types'
import { cn } from '@/lib/utils'

function wording({ state, is_local }: Engine): [title: string, text: string] {
  if (state === 'working')
    return [
      'AI Monitoring Active',
      is_local
        ? 'Local AI analysis is monitoring conversations.'
        : 'Cloud AI analysis is monitoring conversations, so transcripts leave this computer.',
    ]
  if (state === 'unchecked') return ['AI Monitoring Starting', 'The AI has not answered yet.']
  if (state === 'failing')
    return [
      'AI Monitoring Not Active',
      'Conversations are not analyzed. Transcription and fixed emergency phrases still work. Tell an administrator.',
    ]
  return [
    'AI Monitoring Off',
    'Only fixed patterns are checked, and they miss most real concerns.',
  ]
}

/** Whether the AI is at work, without the technical side. That is under System Health. */
export function AiMonitoring() {
  const { data, isError } = useQuery({
    queryKey: ['engine'],
    queryFn: api.engine,
    refetchInterval: 30_000,
  })
  if (!data && !isError) return null
  // An old answer says nothing once the server stops answering.
  const [title, text] =
    data && !isError ? wording(data) : ['AI Status Unknown', 'The status cannot be read right now.']
  const connected = !isError && data?.state === 'working'
  return (
    <div className="flex items-start gap-3">
      <BrainCircuit
        aria-hidden
        className={cn('mt-0.5 size-5 shrink-0', connected ? 'text-primary' : 'text-high')}
      />
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h2 className="text-[15px] font-semibold">{title}</h2>
          <p className="flex items-center gap-1.5 text-[13px] font-medium">
            <span
              aria-hidden
              className={cn('size-2 rounded-full', connected ? 'bg-ok' : 'bg-high')}
            />
            {connected ? 'Connected' : 'Disconnected'}
          </p>
        </div>
        <p className="mt-0.5 text-muted-foreground">{text}</p>
      </div>
    </div>
  )
}
