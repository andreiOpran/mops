import { useEffect, useState, type FormEvent } from 'react'
import { Download } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { BackLink, ErrorMessage, LoadingCard, Metric, Notice } from '@/components/common'
import { DateFields } from '@/components/fields'
import { useKept } from '@/navigation'
import { exportUrl, lineStats, VEHICLE_LABELS, type LineStats } from './api.ts'
import LineBadge from './LineBadge.tsx'
import LineDistribution from './LineDistribution.tsx'
import LinePatterns from './LinePatterns.tsx'
import { minutes, percent, rangeError as checkRange } from './format.ts'

function LineStatsPage({ routeId }: { routeId: string }) {
  const [range, setRange] = useKept<{ dateFrom?: string; dateTo?: string }>('range', {})
  const [stats, setStats] = useState<LineStats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rangeError, setRangeError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    lineStats(routeId, range, controller.signal)
      .then((data) => {
        setStats(data)
        setError(null)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message === 'HTTP 404' ? 'Linia nu există.' : err.message)
      })
    return () => controller.abort()
  }, [routeId, range])

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const dateFrom = String(form.get('date_from'))
    const dateTo = String(form.get('date_to'))
    const problem = checkRange(dateFrom, dateTo)
    setRangeError(problem)
    if (!problem) setRange({ dateFrom, dateTo })
  }

  if (error) {
    return (
      <div className="space-y-4">
        <BackLink href="#/analysis" />
        <ErrorMessage>{error}</ErrorMessage>
      </div>
    )
  }
  if (!stats) return <LoadingCard />

  return (
    <div className="space-y-4">
      <BackLink href="#/analysis" />
      <div className="flex items-center gap-3">
        <LineBadge number={stats.short_name} color={stats.color} large />
        <h1 className="text-xl font-semibold">{VEHICLE_LABELS[stats.vehicle_type]}</h1>
      </div>

      <Card size="sm">
        <CardContent>
          {/* key: reset the inputs to the range the server actually used */}
          <form
            onSubmit={onSubmit}
            key={`${stats.date_from}/${stats.date_to}`}
            className="grid grid-cols-2 items-end gap-3 sm:grid-cols-[1fr_1fr_auto]"
          >
            <DateFields dateFrom={stats.date_from} dateTo={stats.date_to} />
            <Button type="submit" className="col-span-2 h-10 sm:col-span-1">
              Afișează
            </Button>
          </form>
          {rangeError && <p className="mt-2 text-sm text-destructive">{rangeError}</p>}
        </CardContent>
      </Card>

      {stats.message ? (
        <Notice>{stats.message}</Notice>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {stats.directions.map((d) => (
            <Card key={d.direction_id ?? 'unknown'} size="sm">
              <CardHeader>
                <CardTitle>{d.headsign ?? 'Sens necunoscut'}</CardTitle>
                <CardDescription>{d.observation_count.toLocaleString('ro-RO')} observații</CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-2">
                <Metric label="Medie" value={minutes(d.mean_delay_seconds)} />
                <Metric label="Mediană" value={minutes(d.median_delay_seconds)} />
                <Metric label="Percentila 90" value={minutes(d.p90_delay_seconds)} />
                <Metric label="La timp" value={percent(d.on_time_pct)} />
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <LinePatterns routeId={routeId} range={range} />
      <LineDistribution routeId={routeId} range={range} />

      <Button variant="outline" asChild className="w-full sm:w-auto">
        <a href={exportUrl({ routeId: stats.route_id, dateFrom: stats.date_from, dateTo: stats.date_to })} download>
          <Download />
          Exportă CSV
        </a>
      </Button>
    </div>
  )
}

export default LineStatsPage
