import { Check, Clock, Minus, TriangleAlert, type LucideIcon } from 'lucide-react'
import { cn } from '@/lib/utils'
import { MIN_OBSERVATIONS, typicalDelay, verdict, worstCaseDelay, type Verdict } from '@/friendly'

const STYLE: Record<Verdict['tone'], { tile: string; text: string; bar: string; icon: LucideIcon }> = {
  good: { tile: 'bg-good text-good-foreground', text: 'text-good-foreground', bar: 'bg-good-accent', icon: Check },
  fair: { tile: 'bg-fair text-fair-foreground', text: 'text-fair-foreground', bar: 'bg-fair-accent', icon: Clock },
  poor: { tile: 'bg-poor text-poor-foreground', text: 'text-poor-foreground', bar: 'bg-poor-accent', icon: TriangleAlert },
}

// Status: the icon in a small tinted tile, then the label in the same tone.
// No border, no pill.
export function StatusBadge({
  onTimePct,
  medianSeconds,
  observations,
  className,
}: {
  onTimePct: number | null
  medianSeconds: number | null
  observations: number
  className?: string
}) {
  if (onTimePct === null || medianSeconds === null || observations < MIN_OBSERVATIONS) {
    return (
      <span className={cn('inline-flex items-center gap-1.5 text-xs whitespace-nowrap text-muted-foreground', className)}>
        <span className="flex size-5 items-center justify-center rounded-md bg-muted">
          <Minus className="size-3" strokeWidth={2.5} />
        </span>
        {observations === 0 ? 'Fără date' : 'Prea puține date'}
      </span>
    )
  }
  const v = verdict(onTimePct, medianSeconds)
  const { tile, text, icon: Icon } = STYLE[v.tone]
  return (
    <span className={cn('inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap', text, className)}>
      <span className={cn('flex size-5 items-center justify-center rounded-md', tile)}>
        <Icon className="size-3" strokeWidth={2.5} />
      </span>
      {v.label}
    </span>
  )
}

// Share of arrivals on time: one large figure and a thin bar.
export function OnTimeMeter({ onTimePct, medianSeconds }: { onTimePct: number; medianSeconds: number }) {
  const { bar } = STYLE[verdict(onTimePct, medianSeconds).tone]
  return (
    <div className="space-y-2">
      <div className="flex items-baseline gap-2">
        <span className="text-4xl font-semibold tracking-tight tabular-nums">{Math.round(onTimePct)}%</span>
        <span className="text-sm text-muted-foreground">sosiri la timp</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted">
        <div className={cn('h-full rounded-full', bar)} style={{ width: `${Math.min(100, Math.max(0, onTimePct))}%` }} />
      </div>
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2.5 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{value}</dd>
    </div>
  )
}

// The share on time, the usual delay and what 9 arrivals out of 10 stay within.
export function DelaySummary({ stats }: {
  stats: { on_time_pct: number | null; median_delay_seconds: number | null; p90_delay_seconds: number | null }
}) {
  return (
    <div className="space-y-3">
      {stats.on_time_pct !== null && stats.median_delay_seconds !== null && (
        <OnTimeMeter onTimePct={stats.on_time_pct} medianSeconds={stats.median_delay_seconds} />
      )}
      <dl className="divide-y border-t">
        {stats.median_delay_seconds !== null && <Row label="De obicei" value={typicalDelay(stats.median_delay_seconds)} />}
        {stats.p90_delay_seconds !== null && (
          <Row label="În 9 din 10 cazuri" value={worstCaseDelay(stats.p90_delay_seconds)} />
        )}
      </dl>
    </div>
  )
}

// 24 slim bars, one per hour of the day; the worst hours in the "poor" tone.
export function HourStrip({
  hours,
  worst,
}: {
  hours: { hour: number; mean_delay_seconds: number | null }[]
  worst: number[]
}) {
  const max = Math.max(1, ...hours.map((h) => Math.max(0, h.mean_delay_seconds ?? 0)))
  return (
    <div>
      <div className="flex h-20 items-end gap-[3px]">
        {hours.map((h) => (
          <div
            key={h.hour}
            title={`${String(h.hour).padStart(2, '0')}:00`}
            className={cn(
              'flex-1 rounded-[2px]',
              h.mean_delay_seconds === null ? 'bg-transparent' : worst.includes(h.hour) ? 'bg-poor-accent' : 'bg-muted-foreground/20',
            )}
            style={{ height: `${Math.max(6, (Math.max(0, h.mean_delay_seconds ?? 0) / max) * 100)}%` }}
          />
        ))}
      </div>
      <div className="mt-1.5 flex justify-between text-[11px] text-muted-foreground tabular-nums">
        <span>00</span>
        <span>06</span>
        <span>12</span>
        <span>18</span>
        <span>24</span>
      </div>
    </div>
  )
}
