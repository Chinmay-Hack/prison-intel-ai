import { useQuery } from '@tanstack/react-query'
import { Card, CardHeader } from '@/components/ui/card'
import { api } from '@/lib/api'
import { formatDateTime } from '@/lib/format'
import { CATEGORY_LABEL } from '@/lib/labels'
import type { Evaluation, Score } from '@/lib/types'

const percent = (value: number | null) => (value === null ? 'none' : `${Math.round(value * 100)}%`)
const range = (value: [number, number] | null) =>
  value && `${percent(value[0])} to ${percent(value[1])}`

/** Measured results on fictional conversations the model was never tuned on. */
export function EvaluationCard() {
  const { data } = useQuery({ queryKey: ['evaluation'], queryFn: api.evaluation })
  if (!data) return null
  const { model: figures } = data.metrics
  const { detection } = figures
  const headline: [string, string, string | null][] = [
    ['Alerts that were right', percent(detection.precision), range(detection.precision_95)],
    ['Concerns found', percent(detection.recall), range(detection.recall_95)],
    ['Harmless calls flagged', percent(detection.false_positive_rate), `${detection.fp} of ${figures.negative}`],
    ['Emergencies found', percent(figures.emergency_recall), range(figures.emergency_recall_95)],
  ]
  return (
    <Card>
      <CardHeader
        title="Measured on fictional test conversations"
        description={`${data.engine}, ${figures.conversations} held-out conversations, ${formatDateTime(data.created_at)}`}
      />
      <div className="space-y-4 px-5 pb-5">
        <dl className="grid grid-cols-2 gap-x-8 gap-y-3 sm:grid-cols-4">
          {headline.map(([label, value, note]) => (
            <div key={label}>
              <dt className="text-[13px] text-muted-foreground">{label}</dt>
              <dd className="text-xl font-semibold tabular-nums">{value}</dd>
              <dd className="text-[13px] text-muted-foreground">{note}</dd>
            </div>
          ))}
        </dl>
        <Categories scores={figures.per_category} />
        <p className="max-w-3xl text-[13px] text-muted-foreground">
          The ranges show how far the true value could be with so few examples. The conversations
          and their labels were written by one author and still need independent human reviewers, so
          these figures say nothing certain about real calls.
        </p>
      </div>
    </Card>
  )
}

function Categories({ scores }: { scores: Evaluation['metrics']['model']['per_category'] }) {
  return (
    <details>
      <summary className="w-fit cursor-pointer font-medium text-primary hover:underline">
        Results by category
      </summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[30rem] text-left">
          <thead className="text-[13px] text-muted-foreground">
            <tr>
              <th className="py-1.5 font-medium">Category</th>
              <th className="font-medium">Found</th>
              <th className="font-medium">Missed</th>
              <th className="font-medium">Raised wrongly</th>
              <th className="font-medium">F1</th>
            </tr>
          </thead>
          <tbody className="divide-y border-t tabular-nums">
            {(Object.entries(scores) as [keyof typeof scores, Score][]).map(([category, score]) => (
              <tr key={category}>
                <td className="py-1.5">{CATEGORY_LABEL[category]}</td>
                <td>{score.tp}</td>
                <td>{score.fn}</td>
                <td>{score.fp}</td>
                <td>{score.f1?.toFixed(2) ?? 'none'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}
