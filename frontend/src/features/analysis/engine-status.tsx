import { useMutation, useQueryClient } from '@tanstack/react-query'
import { BrainCircuit, RefreshCw, TriangleAlert } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { api, errorMessage } from '@/lib/api'
import { formatRelative } from '@/lib/format'
import type { Engine } from '@/lib/types'
import { cn } from '@/lib/utils'

function title({ state, provider }: Engine): string {
  if (state === 'not_configured') return 'Development rules are in use, not AI'
  if (state === 'unchecked') return 'The AI model is starting and has not answered yet'
  if (state === 'failing') return 'The AI model is not working, so conversations are not analyzed'
  return provider === 'ollama'
    ? 'Ollama is connected and the AI model runs on this computer'
    : 'Cloud AI is connected, so transcripts leave this computer'
}

/** For administrators. Says which engine is really at work. It never claims AI before the model has answered. */
export function EngineStatus({ engine }: { engine: Engine }) {
  const client = useQueryClient()
  const check = useMutation({
    mutationFn: api.checkEngine,
    onSuccess: (latest) => {
      client.setQueryData(['engine'], latest)
      client.invalidateQueries({ queryKey: ['intelligence'] })
      client.invalidateQueries({ queryKey: ['health'] })
    },
  })
  const works = engine.state === 'working'
  const Icon = works ? BrainCircuit : TriangleAlert
  return (
    <div className="flex max-w-3xl items-start gap-3">
      <Icon
        aria-hidden
        className={cn('mt-0.5 size-5 shrink-0', works ? 'text-primary' : 'text-high')}
      />
      <div className="min-w-0">
        <h2 className="text-[15px] font-semibold">{title(engine)}</h2>
        {engine.state === 'not_configured' ? (
          <p className="mt-1">
            AI is switched off in the settings file. Fixed patterns stand in, and they miss most
            real concerns.
          </p>
        ) : (
          <>
            <p className="mt-1">
              {works
                ? 'It reads the whole conversation so far and weighs what the words mean together.'
                : engine.detail}
            </p>
            {engine.state === 'failing' && (
              <p className="mt-1">
                Transcription goes on, and fixed emergency phrases are still checked. Nothing
                replaces the AI analysis.
              </p>
            )}
            <p className="mt-1 text-[13px] text-muted-foreground">
              Model <span className="font-mono">{engine.model}</span>
              {engine.memory_gb !== null &&
                `, ${engine.memory_gb} GB in memory, ${Math.round((engine.on_gpu ?? 0) * 100)}% on the GPU`}
              {engine.checked_at && `, checked ${formatRelative(engine.checked_at)}`}
            </p>
            {/* Quiet while the AI works, so it does not read as a warning. */}
            <Button
              variant={works ? 'ghost' : 'outline'}
              size="sm"
              className={works ? 'mt-1 -ml-3 text-primary' : 'mt-3'}
              disabled={check.isPending}
              onClick={() => check.mutate()}
            >
              <RefreshCw className={cn(check.isPending && 'animate-spin')} />
              {check.isPending ? 'Testing' : 'Test again'}
            </Button>
            {check.error && (
              <p role="alert" className="mt-1 text-[13px] text-destructive">
                {errorMessage(check.error)}
              </p>
            )}
          </>
        )}
      </div>
    </div>
  )
}
