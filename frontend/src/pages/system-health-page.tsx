import { useQuery } from '@tanstack/react-query'
import { ErrorState } from '@/components/feedback'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { EngineStatus } from '@/features/analysis/engine-status'
import { HealthCard } from '@/features/dashboard/health-card'
import { api } from '@/lib/api'

const EVERY = 30_000

/** The technical side of the system, for administrators. */
export default function SystemHealthPage() {
  const engine = useQuery({ queryKey: ['engine'], queryFn: api.engine, refetchInterval: EVERY })
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[22px] font-semibold tracking-tight">System Health</h1>
        <p className="text-muted-foreground">
          The AI connection, this computer and every service. Other roles only see whether it works.
        </p>
      </div>
      <div className="grid items-start gap-5 xl:grid-cols-[1fr_420px]">
        <div className="min-w-0 space-y-5">
          <Card className="p-5">
            {engine.error ? (
              <ErrorState error={engine.error} onRetry={() => engine.refetch()} />
            ) : engine.data ? (
              <EngineStatus engine={engine.data} />
            ) : (
              <Skeleton className="h-24" />
            )}
          </Card>
          <ComputerCard />
        </div>
        <HealthCard />
      </div>
    </div>
  )
}

const share = (used: number | null, total: number | null) =>
  used === null || total === null
    ? 'Cannot be read'
    : `${used.toFixed(1)} of ${total.toFixed(1)} GB`
const gigabytes = (megabytes: number | null) => megabytes === null ? null : megabytes / 1024

function ComputerCard() {
  const { data, error, refetch } = useQuery({
    queryKey: ['computer-load'],
    queryFn: api.computerLoad,
    refetchInterval: 5000,
  })
  const items: [string, string][] = data
    ? [
        ['Graphics card', data.gpu_name ?? 'Cannot be read'],
        ['GPU utilisation', data.gpu_percent === null ? 'Cannot be read' : `${data.gpu_percent}%`],
        ['Graphics memory', share(gigabytes(data.gpu_memory_used_mb), gigabytes(data.gpu_memory_total_mb))],
        ['Main memory', share(data.memory_used_gb, data.memory_total_gb)],
      ]
    : []
  return (
    <Card>
      <CardHeader title="This computer" description="Measured now, all programs included" />
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : data ? (
        <dl className="grid gap-x-8 gap-y-3 px-5 pb-5 sm:grid-cols-2">
          {items.map(([label, value]) => (
            <div key={label}>
              <dt className="text-[13px] text-muted-foreground">{label}</dt>
              <dd className="font-medium tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <Skeleton className="mx-5 mb-5 h-20" />
      )}
    </Card>
  )
}
