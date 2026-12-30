import { formatDateTime } from '@/lib/format'
import { engineLabel } from '@/lib/labels'
import type { Provenance as Origin } from '@/lib/types'

const CONTEXT: Record<NonNullable<Origin['context_completeness']>, string> = {
  whole: 'The whole conversation was read',
  so_far: 'Only the part heard so far was read',
  stopped_early: 'Monitoring was stopped early, so the end is missing',
}

/** Where the observation came from. Five separate facts, never one combined score. */
export function Provenance({ origin, verified }: { origin: Origin; verified: boolean }) {
  if (!origin.analyzed_at) return null
  const clarity = origin.transcription_clarity
  const facts: [string, string | null][] = [
    ['Evidence', `${origin.evidence_line_count} quoted, all found in the stored transcript`],
    ['Context', origin.context_completeness && CONTEXT[origin.context_completeness]],
    [
      'Speech recognition',
      clarity === null
        ? null
        : `${clarity >= 0.85 ? 'Clear' : clarity >= 0.65 ? 'Partly unclear' : 'Unclear'}, word certainty ${clarity.toFixed(2)} of 1`,
    ],
    [
      'Model’s own rating',
      origin.model_confidence === null
        ? null
        : `${origin.model_confidence.toFixed(2)} of 1. Not a probability`,
    ],
    ['Officer check', verified ? 'Recorded by an officer' : 'Not verified'],
    [
      'Produced by',
      [engineLabel(origin.engine), origin.prompt_version && `instructions ${origin.prompt_version}`]
        .filter(Boolean)
        .join(', '),
    ],
    ['Analyzed', formatDateTime(origin.analyzed_at)],
    ['Session', origin.session_code],
  ]
  return (
    <details className="border-t border-dashed border-navy-300 pt-3">
      <summary className="w-fit cursor-pointer font-medium text-primary hover:underline">
        How reliable is this?
      </summary>
      <dl className="mt-2 grid grid-cols-[8.5rem_1fr] gap-x-3 gap-y-1.5 text-[13px]">
        {facts.map(
          ([label, value]) =>
            value && (
              <div key={label} className="contents">
                <dt className="text-muted-foreground">{label}</dt>
                <dd className="min-w-0 break-words">{value}</dd>
              </div>
            ),
        )}
      </dl>
    </details>
  )
}
