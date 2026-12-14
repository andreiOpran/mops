import { useEffect, useState, type FormEvent } from 'react'
import { ChevronRight, Download } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { BackLink, ErrorMessage, LoadingCard, Metric, Notice } from '@/components/common'
import { DateFields, TimeFields } from '@/components/fields'
import { useKept } from '@/navigation'
import { exportUrl, stopStats, VEHICLE_LABELS, type DelayStats, type StopStats, type StopStatsQuery } from './api.ts'
import LineBadge from './LineBadge.tsx'
import { minutes, percent, rangeError } from './format.ts'

// "07:00:00" -> "07:00", the value of an <input type="time">.
function hhmm(value: string | null): string {
  return value ? value.slice(0, 5) : ''
}

// Error for a time window the API would reject, or null. Empty = all day.
function timeWindowError(timeFrom: string, timeTo: string): string | null {
  if (!timeFrom !== !timeTo) return 'Completați ambele ore ale intervalului sau niciuna.'
  if (timeFrom && timeFrom === timeTo) return 'Ora de început și ora de sfârșit trebuie să fie diferite.'
  return null
}

function Metrics({ stats }: { stats: DelayStats }) {
  const value = (seconds: number | null) => (seconds === null ? '—' : minutes(seconds))
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      <Metric label="Medie" value={value(stats.mean_delay_seconds)} />
      <Metric label="Mediană" value={value(stats.median_delay_seconds)} />
      <Metric label="Percentila 90" value={value(stats.p90_delay_seconds)} />
      <Metric label="La timp" value={stats.on_time_pct === null ? '—' : percent(stats.on_time_pct)} />
    </div>
  )
}

function observations(count: number): string {
  return `${count.toLocaleString('ro-RO')} observații`
}

function StopStatsPage({ stopId }: { stopId: string }) {
  const [query, setQuery] = useKept<StopStatsQuery>('query', {})
  const [stats, setStats] = useState<StopStats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    stopStats(stopId, query, controller.signal)
      .then((data) => {
        setStats(data)
        setError(null)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message === 'HTTP 404' ? 'Stația nu există.' : err.message)
      })
    return () => controller.abort()
  }, [stopId, query])

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const dateFrom = String(form.get('date_from'))
    const dateTo = String(form.get('date_to'))
    const timeFrom = String(form.get('time_from') ?? '')
    const timeTo = String(form.get('time_to') ?? '')
    const problem = rangeError(dateFrom, dateTo) ?? timeWindowError(timeFrom, timeTo)
    setFormError(problem)
    if (!problem) setQuery({ dateFrom, dateTo, timeFrom: timeFrom || undefined, timeTo: timeTo || undefined })
  }

  function allDay() {
    setFormError(null)
    setQuery({ dateFrom: query.dateFrom, dateTo: query.dateTo })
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
      <div>
        <h1 className="text-xl font-semibold">{stats.name}</h1>
        {stats.description && <p className="text-sm text-muted-foreground">{stats.description}</p>}
      </div>

      <Card size="sm">
        <CardContent>
          {/* key: reset the inputs to what the server actually used */}
          <form
            onSubmit={onSubmit}
            key={`${stats.date_from}/${stats.date_to}/${stats.time_from}/${stats.time_to}`}
            className="grid grid-cols-2 items-end gap-3 sm:grid-cols-4"
          >
            <DateFields dateFrom={stats.date_from} dateTo={stats.date_to} />
            <TimeFields timeFrom={hhmm(stats.time_from)} timeTo={hhmm(stats.time_to)} />
            <Button type="submit" className={stats.time_from === null ? 'col-span-2 h-10 sm:col-span-4' : 'h-10 sm:col-span-2'}>
              Afișează
            </Button>
            {stats.time_from !== null && (
              <Button type="button" variant="outline" className="h-10 sm:col-span-2" onClick={allDay}>
                Toată ziua
              </Button>
            )}
          </form>
          {formError && <p className="mt-2 text-sm text-destructive">{formError}</p>}
        </CardContent>
      </Card>

      {stats.message ? (
        <Notice>{stats.message}</Notice>
      ) : (
        <Card size="sm">
          <CardHeader>
            <CardTitle>Toate liniile</CardTitle>
            <CardDescription>
              {observations(stats.total.observation_count)}
              {stats.time_from && ` · ${hhmm(stats.time_from)}–${hhmm(stats.time_to)}`}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Metrics stats={stats.total} />
          </CardContent>
        </Card>
      )}

      <div className="space-y-3">
        {stats.lines.map((line) => (
          <Card key={line.route_id} size="sm">
            <CardHeader>
              <a href={`#/analysis/lines/${encodeURIComponent(line.route_id)}`} className="flex items-center gap-3">
                <LineBadge number={line.short_name} color={line.color} />
                <div className="min-w-0">
                  <CardTitle className="truncate">{line.headsign ?? VEHICLE_LABELS[line.vehicle_type]}</CardTitle>
                  <CardDescription>{observations(line.observation_count)}</CardDescription>
                </div>
                <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground" />
              </a>
            </CardHeader>
            {line.observation_count > 0 && (
              <CardContent className="space-y-3">
                <Metrics stats={line} />
                <Button variant="ghost" size="sm" asChild className="-ml-2">
                  <a
                    href={exportUrl({
                      routeId: line.route_id,
                      stopId: stats.stop_id,
                      dateFrom: stats.date_from,
                      dateTo: stats.date_to,
                    })}
                    download
                  >
                    <Download />
                    CSV
                  </a>
                </Button>
              </CardContent>
            )}
          </Card>
        ))}
      </div>

      <Button variant="outline" asChild className="w-full sm:w-auto">
        <a href={exportUrl({ stopId: stats.stop_id, dateFrom: stats.date_from, dateTo: stats.date_to })} download>
          <Download />
          Exportă CSV
        </a>
      </Button>
    </div>
  )
}

export default StopStatsPage
