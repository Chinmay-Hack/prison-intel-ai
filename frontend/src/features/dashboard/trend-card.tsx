import { ChartColumn, Table2 } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { EmptyState } from '@/components/feedback'
import { Button } from '@/components/ui/button'
import { Card, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { formatDay } from '@/lib/format'
import { PRIORITY_LABEL } from '@/lib/labels'
import { type DashboardOverview, PRIORITIES, type Priority, type TrendPoint } from '@/lib/types'

const FILL: Record<Priority, string> = {
  critical: 'var(--color-critical)',
  high: 'var(--color-high)',
  medium: 'var(--color-medium)',
  low: 'var(--color-low)',
}

const period = ({ start, end }: TrendPoint) =>
  start === end ? formatDay(start) : `${formatDay(start)} to ${formatDay(end)}`

export function TrendCard({ data }: { data: DashboardOverview | undefined }) {
  const [asTable, setAsTable] = useState(false)
  const totals = data && sumByPriority(data.trend)

  return (
    <Card className="flex flex-col">
      <CardHeader
        title="Alert trend"
        description={data ? `Alerts raised per ${data.trend_bucket}, by priority` : 'Loading'}
        action={
          <Button variant="outline" size="sm" onClick={() => setAsTable((shown) => !shown)}>
            {asTable ? <ChartColumn /> : <Table2 />}
            {asTable ? 'Show chart' : 'Show table'}
          </Button>
        }
      />
      {totals && (
        <ul className="flex flex-wrap gap-x-5 gap-y-1 px-5 pb-2 text-[13px]">
          {PRIORITIES.map((priority) => (
            <li key={priority} className="flex items-center gap-1.5 text-muted-foreground">
              <span
                aria-hidden
                className="size-2.5 rounded-[3px]"
                style={{ background: FILL[priority] }}
              />
              {PRIORITY_LABEL[priority]}
              <span className="font-medium text-foreground tabular-nums">{totals[priority]}</span>
            </li>
          ))}
        </ul>
      )}
      <div className="relative min-h-66 flex-1 [&>*]:absolute [&>*]:inset-x-3 [&>*]:top-0 [&>*]:bottom-3">
        {!data ? (
          <Skeleton />
        ) : asTable ? (
          <TrendTable points={data.trend} />
        ) : data.kpis.total_alerts.value === 0 ? (
          <EmptyState className="content-center">No alerts match these filters.</EmptyState>
        ) : (
          <TrendChart points={data.trend} />
        )}
      </div>
    </Card>
  )
}

function sumByPriority(points: TrendPoint[]): Record<Priority, number> {
  const totals = { critical: 0, high: 0, medium: 0, low: 0 }
  for (const point of points) for (const priority of PRIORITIES) totals[priority] += point[priority]
  return totals
}

function TrendChart({ points }: { points: TrendPoint[] }) {
  return (
    <div>
      <ResponsiveContainer width="100%" height="100%">
      <BarChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barCategoryGap="22%">
        <CartesianGrid vertical={false} stroke="var(--color-grid)" />
        <XAxis
          dataKey="start"
          tickFormatter={formatDay}
          tickLine={false}
          axisLine={{ stroke: 'var(--color-input)' }}
          tick={{ fill: 'var(--color-muted-foreground)', fontSize: 12 }}
          minTickGap={24}
          tickMargin={8}
        />
        <YAxis
          allowDecimals={false}
          width={32}
          tickLine={false}
          axisLine={false}
          tick={{ fill: 'var(--color-muted-foreground)', fontSize: 12 }}
        />
        <Tooltip
          cursor={{ fill: 'var(--color-accent)' }}
          isAnimationActive={false}
          content={({ active, payload }) => {
            const point = payload?.[0]?.payload as TrendPoint | undefined
            return active && point ? <TrendTooltip point={point} /> : null
          }}
        />
        {/* Critical sits on the baseline so its height can be compared directly. */}
        {PRIORITIES.map((priority) => (
          <Bar
            key={priority}
            dataKey={priority}
            name={PRIORITY_LABEL[priority]}
            stackId="alerts"
            fill={FILL[priority]}
            maxBarSize={22}
            isAnimationActive={false}
            shape={(props: object) => <Segment {...(props as SegmentProps)} priority={priority} />}
          />
        ))}
      </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

interface SegmentProps {
  x: number
  y: number
  width: number
  height: number
  fill: string
  payload: TrendPoint
}

/** Leaves a 2px gap above each segment and rounds only the top of the column. */
function Segment({
  x,
  y,
  width,
  height,
  fill,
  payload,
  priority,
}: SegmentProps & { priority: Priority }) {
  if (!height || height <= 0) return null
  const above = PRIORITIES.slice(PRIORITIES.indexOf(priority) + 1)
  const isTop = above.every((other) => !payload[other])
  const top = isTop ? y : y + 2
  const bottom = y + height
  const r = isTop ? Math.min(4, width / 2, height) : 0
  return (
    <path
      fill={fill}
      d={`M${x},${bottom}V${top + r}Q${x},${top} ${x + r},${top}H${x + width - r}Q${x + width},${top} ${x + width},${top + r}V${bottom}Z`}
    />
  )
}

function TrendTooltip({ point }: { point: TrendPoint }) {
  return (
    <div className="min-w-40 rounded-md border bg-popover p-3 text-[13px] shadow-pop">
      <p className="flex justify-between gap-4 font-medium">
        <span>{period(point)}</span>
        <span className="tabular-nums">{point.total}</span>
      </p>
      <ul className="mt-1.5 space-y-0.5">
        {PRIORITIES.map((priority) => (
          <li key={priority} className="flex items-center gap-1.5 text-muted-foreground">
            <span
              aria-hidden
              className="size-2 rounded-[2px]"
              style={{ background: FILL[priority] }}
            />
            {PRIORITY_LABEL[priority]}
            <span className="ml-auto pl-4 text-foreground tabular-nums">{point[priority]}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function TrendTable({ points }: { points: TrendPoint[] }) {
  return (
    <div className="overflow-auto px-2" tabIndex={0} role="region" aria-label="Alert trend table">
      <table className="w-full text-[13px] tabular-nums">
        <thead className="sticky top-0 bg-card text-muted-foreground">
          <tr className="border-b">
            <th className="py-1.5 text-left font-medium">Period</th>
            {PRIORITIES.map((priority) => (
              <th key={priority} className="py-1.5 text-right font-medium">
                {PRIORITY_LABEL[priority]}
              </th>
            ))}
            <th className="py-1.5 text-right font-medium">Total</th>
          </tr>
        </thead>
        <tbody>
          {points.toReversed().map((point) => (
            <tr key={point.start} className="border-b last:border-0">
              <td className="py-1.5">{period(point)}</td>
              {PRIORITIES.map((priority) => (
                <td key={priority} className="py-1.5 text-right">
                  {point[priority]}
                </td>
              ))}
              <td className="py-1.5 text-right font-medium">{point.total}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
