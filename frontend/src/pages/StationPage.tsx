import { useEffect, useState } from 'react'
import { BarChart3, ChevronRight } from 'lucide-react'
import { Card } from '@/components/ui/card'
import { BackLink, ErrorMessage, LoadingCard, Notice } from '@/components/common'
import FavoriteButton from '@/components/FavoriteButton'
import LiveArrivals from '@/components/LiveArrivals'
import { StatusBadge } from '@/components/friendly'
import { MIN_OBSERVATIONS, typicalDelay } from '@/friendly'
import { stationStats, type StationStats, type StopStatsQuery } from '@/api'
import LineBadge from '@/LineBadge'
import { cn } from '@/lib/utils'
import { useKept } from '@/navigation'

// Times of day a traveller thinks in, as scheduled-time windows (decision 17).
const PERIODS: { label: string; timeFrom?: string; timeTo?: string }[] = [
  { label: 'Toată ziua' },
  { label: 'Dimineața', timeFrom: '06:00', timeTo: '10:00' },
  { label: 'Prânz', timeFrom: '10:00', timeTo: '16:00' },
  { label: 'Seara', timeFrom: '16:00', timeTo: '20:00' },
  { label: 'Noaptea', timeFrom: '20:00', timeTo: '06:00' },
]

// Every line and direction calling at the station, each judged on its arrivals
// there only (it can differ from the same line over its whole route).
export function StationLines({ stats }: { stats: StationStats }) {
  return (
    <div className="space-y-2">
      <p className="px-1 text-xs text-muted-foreground">La această stație · ultimele 7 zile</p>
      <Card className="gap-0 py-0">
        <ul className="divide-y">
          {stats.lines.map((line) => (
            <li key={`${line.route_id}-${line.direction_id}`}>
              <a
                href={`#/lines/${encodeURIComponent(line.route_id)}/at/${encodeURIComponent(stats.station_id)}`}
                className="flex min-h-16 items-center gap-3 px-4 py-3 transition-colors hover:bg-muted/50"
              >
                <LineBadge number={line.short_name} color={line.color} />
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="text-sm font-medium break-words">{line.headsign ? `Spre ${line.headsign}` : 'Linie'}</div>
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <StatusBadge
                      onTimePct={line.on_time_pct}
                      medianSeconds={line.median_delay_seconds}
                      observations={line.observation_count}
                    />
                    {line.median_delay_seconds !== null && line.observation_count >= MIN_OBSERVATIONS && (
                      <span className="text-xs text-muted-foreground">{typicalDelay(line.median_delay_seconds)}</span>
                    )}
                  </div>
                </div>
                <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
              </a>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}

// The traveller's view of a station: the lines that call there (all its
// platforms, both directions) and how reliable each one is, at the time of day
// they travel. The platforms stay reachable for detailed analysis.
function StationPage({ stationId }: { stationId: string }) {
  const [period, setPeriod] = useKept('period', 0)
  const [stats, setStats] = useState<StationStats | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const { timeFrom, timeTo } = PERIODS[period]
    const query: StopStatsQuery = { timeFrom, timeTo }
    const controller = new AbortController()
    stationStats(stationId, query, controller.signal)
      .then((data) => {
        setStats(data)
        setError(null)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message === 'HTTP 404' ? 'Stația nu există.' : err.message)
      })
    return () => controller.abort()
  }, [stationId, period])

  if (error) {
    return (
      <div className="space-y-4">
        <BackLink />
        <ErrorMessage>{error}</ErrorMessage>
      </div>
    )
  }
  if (!stats) return <LoadingCard />

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="space-y-3">
        <LiveArrivals stationId={stationId} />
      </div>

      <div className="space-y-3">
        <BackLink />
        <div className="flex items-center gap-3">
          <div className="min-w-0 flex-1">
            <h1 className="text-xl font-semibold tracking-tight">{stats.name}</h1>
            <p className="text-sm text-muted-foreground">
              {[stats.description, stats.platforms.length > 1 ? `${stats.platforms.length} peroane` : null]
                .filter(Boolean)
                .join(' · ')}
            </p>
          </div>
          <FavoriteButton kind="stations" id={stats.station_id} name={stats.name} />
        </div>
      </div>

      <div className="space-y-3">
        {/* segmented control: when the traveller rides */}
        <div className="flex overflow-x-auto rounded-lg bg-muted p-1 [scrollbar-width:none]" role="tablist">
          {PERIODS.map((p, i) => (
            <button
              key={p.label}
              type="button"
              role="tab"
              aria-selected={i === period}
              onClick={() => setPeriod(i)}
              className={cn(
                'flex-1 shrink-0 rounded-md px-3 py-1.5 text-sm whitespace-nowrap transition-colors',
                i === period ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              {p.label}
            </button>
          ))}
        </div>

        {stats.lines.length === 0 ? <Notice>{stats.message ?? 'Nicio linie.'}</Notice> : <StationLines stats={stats} />}
      </div>

      <div className="space-y-2">
        <p className="flex items-center gap-1.5 px-1 text-xs text-muted-foreground">
          <BarChart3 className="size-3.5" />
          Analiză detaliată pe peroane
        </p>
        <Card className="gap-0 py-0">
          <ul className="divide-y">
            {stats.platforms.map((p) => (
              <li key={p.stop_id}>
                <a
                  href={`#/analysis/stops/${encodeURIComponent(p.stop_id)}`}
                  className="flex items-center gap-3 px-4 py-3 text-sm transition-colors hover:bg-muted/50"
                >
                  <span className="min-w-0 flex-1 truncate">{p.description ?? p.name}</span>
                  <ChevronRight className="size-4 shrink-0 text-muted-foreground" />
                </a>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  )
}

export default StationPage
