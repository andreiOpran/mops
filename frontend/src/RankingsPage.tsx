import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { BackLink, ErrorMessage, LoadingCard, Notice } from '@/components/common'
import { DateFields } from '@/components/fields'
import { useKept } from '@/navigation'
import { rankings, VEHICLE_LABELS, type RankedDelay, type Rankings } from './api.ts'
import LineBadge from './LineBadge.tsx'
import { MAX_NETWORK_DAYS, minutes, percent, rangeError as checkRange } from './format.ts'

const FIRST = 10
const MORE = 20

// `total`: how many are ranked; the button adds the next ones under the list.
function Ranking({ title, shown, total, loading, onMore, children }: {
  title: string
  shown: number
  total: number
  loading: boolean
  onMore: () => void
  children: ReactNode
}) {
  return (
    <section className="min-w-0 space-y-2">
      <div className="flex items-baseline justify-between gap-3 px-1 text-sm text-muted-foreground">
        <h2 className="font-medium">{title}</h2>
        {shown < total && (
          <span className="text-xs tabular-nums">
            {shown} din {total.toLocaleString('ro-RO')}
          </span>
        )}
      </div>
      {total === 0 ? (
        <Notice>Prea puține observații în intervalul selectat.</Notice>
      ) : (
        <Card className="gap-0 py-0">
          <ol className="divide-y">{children}</ol>
        </Card>
      )}
      {shown < total && (
        <Button variant="secondary" className="h-10 w-full" disabled={loading} onClick={onMore}>
          {loading ? 'Se încarcă…' : `Arată încă ${Math.min(MORE, total - shown)}`}
        </Button>
      )}
    </section>
  )
}

// `longest`: the highest mean delay on the page, the same for both lists, so
// the bars of a line and of a station can be compared.
function RankedRow({ rank, href, badge, name, ends, hint, stats, longest }: {
  rank: number
  href: string
  badge?: ReactNode
  name: string
  // where a line starts and ends
  ends?: string
  hint?: string
  stats: RankedDelay
  longest: number
}) {
  const share = longest > 0 ? Math.max(0, stats.mean_delay_seconds / longest) : 0
  return (
    <li>
      <a href={href} title={hint} className="flex items-center gap-3 px-4 py-3 hover:bg-muted/60 active:bg-muted max-[359px]:px-3">
        <span className="w-5 shrink-0 text-right text-muted-foreground tabular-nums">{rank}</span>
        {badge}
        <div className="min-w-0 flex-1 space-y-2">
          <div>
            <div className="flex items-start justify-between gap-3 max-[359px]:gap-2">
              <div className="min-w-0 font-medium break-words">{name}</div>
              <div className="shrink-0 font-semibold tabular-nums">{minutes(stats.mean_delay_seconds)}</div>
            </div>
            {ends && <div className="truncate text-sm">{ends}</div>}
            <div className="flex justify-between gap-3 text-xs text-muted-foreground max-[359px]:gap-2">
              <div className="truncate">{stats.observation_count.toLocaleString('ro-RO')} observații</div>
              <div className="shrink-0 tabular-nums">{percent(Math.round(stats.on_time_pct))} la timp</div>
            </div>
          </div>
          <div aria-hidden className="h-1 overflow-hidden rounded-full bg-muted">
            <div className="h-full rounded-full bg-muted-foreground/50" style={{ width: `${100 * share}%` }} />
          </div>
        </div>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground max-[359px]:hidden" />
      </a>
    </li>
  )
}

// The lines and stations with the highest mean delay over a period (US-13).
function RankingsPage() {
  const [range, setRange] = useKept<{ dateFrom?: string; dateTo?: string }>('range', {})
  // how many of each list to show; one request brings enough for both
  const [wanted, setWanted] = useKept('wanted', { lines: FIRST, stations: FIRST })
  const limit = Math.max(wanted.lines, wanted.stations)
  const [data, setData] = useState<Rankings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rangeError, setRangeError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    rankings(range, limit, controller.signal)
      .then((result) => {
        setData(result)
        setError(null)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
    return () => controller.abort()
  }, [range, limit])

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const dateFrom = String(form.get('date_from'))
    const dateTo = String(form.get('date_to'))
    const problem = checkRange(dateFrom, dateTo, MAX_NETWORK_DAYS)
    setRangeError(problem)
    if (!problem) {
      setRange({ dateFrom, dateTo })
      setWanted({ lines: FIRST, stations: FIRST })
    }
  }

  if (error) {
    return (
      <div className="space-y-4">
        <BackLink href="#/analysis" />
        <ErrorMessage>{error}</ErrorMessage>
      </div>
    )
  }
  if (!data) return <LoadingCard />

  const lines = data.lines.slice(0, wanted.lines)
  const stations = data.stations.slice(0, wanted.stations)
  const longest = Math.max(0, ...[...lines, ...stations].map((entry) => entry.mean_delay_seconds))

  return (
    <div className="space-y-4">
      <BackLink href="#/analysis" />
      <div>
        <h1 className="text-xl font-semibold">Clasamente</h1>
        <p className="text-sm text-muted-foreground">
          Cele mai mari întârzieri medii, dintre liniile și stațiile cu cel puțin {data.min_observations} de observații.
        </p>
      </div>

      <Card size="sm">
        <CardContent>
          {/* key: reset the inputs to the range the server actually used */}
          <form
            onSubmit={onSubmit}
            key={`${data.date_from}/${data.date_to}`}
            className="grid grid-cols-2 items-end gap-3 sm:grid-cols-[1fr_1fr_auto]"
          >
            <DateFields dateFrom={data.date_from} dateTo={data.date_to} />
            <Button type="submit" className="col-span-2 h-10 sm:col-span-1">
              Afișează
            </Button>
          </form>
          {rangeError && <p className="mt-2 text-sm text-destructive">{rangeError}</p>}
        </CardContent>
      </Card>

      {data.message ? (
        <Notice>{data.message}</Notice>
      ) : (
        <div className="grid items-start gap-x-3 gap-y-5 md:grid-cols-2">
          <Ranking
            title="Linii"
            shown={lines.length}
            total={data.line_count}
            loading={lines.length < Math.min(wanted.lines, data.line_count)}
            onMore={() => setWanted({ ...wanted, lines: lines.length + MORE })}
          >
            {lines.map((line, i) => (
              <RankedRow
                key={line.route_id}
                rank={i + 1}
                href={`#/analysis/lines/${encodeURIComponent(line.route_id)}`}
                badge={
                  // same width for "41" and "N119", so the names line up
                  <span className="flex w-13 shrink-0">
                    <LineBadge number={line.short_name} color={line.color} />
                  </span>
                }
                name={VEHICLE_LABELS[line.vehicle_type]}
                ends={line.termini.join(' – ')}
                hint={line.termini.join(' – ')}
                stats={line}
                longest={longest}
              />
            ))}
          </Ranking>
          <Ranking
            title="Stații"
            shown={stations.length}
            total={data.station_count}
            loading={stations.length < Math.min(wanted.stations, data.station_count)}
            onMore={() => setWanted({ ...wanted, stations: stations.length + MORE })}
          >
            {stations.map((station, i) => (
              <RankedRow
                key={station.station_id}
                rank={i + 1}
                href={`#/stations/${encodeURIComponent(station.station_id)}`}
                name={station.name}
                hint={station.description ?? undefined}
                stats={station}
                longest={longest}
              />
            ))}
          </Ranking>
        </div>
      )}
    </div>
  )
}

export default RankingsPage
