import { useEffect, useState } from 'react'
import { BarChart3 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { BackLink, ErrorMessage, LoadingCard, Notice } from '@/components/common'
import { HourStrip, OnTimeMeter, StatusBadge } from '@/components/friendly'
import { hourRange, MIN_OBSERVATIONS, typicalDelay, worstCaseDelay, worstHours } from '@/friendly'
import {
  linePatterns,
  lineStats,
  stationStats,
  VEHICLE_LABELS,
  type LinePatterns,
  type LineStats,
  type StationStats,
} from '@/api'
import LineBadge from '@/LineBadge'
import LineRouteMap from '@/components/LineRouteMap'

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2.5 text-sm">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{value}</dd>
    </div>
  )
}

// The line at the station the traveller came from: only its arrivals there,
// one row per direction (a station has platforms for both).
function AtStationCard({ station, routeId }: { station: StationStats; routeId: string }) {
  const lines = station.lines.filter((l) => l.route_id === routeId)
  if (lines.length === 0) return null
  return (
    <Card className="bg-muted/40">
      <CardHeader>
        <p className="text-xs text-muted-foreground">La stația</p>
        <CardTitle className="truncate text-base">{station.name}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        {lines.map((line) => {
          const enough = line.on_time_pct !== null && line.observation_count >= MIN_OBSERVATIONS
          return (
            <div key={line.direction_id ?? 'x'} className="space-y-3">
              <div className="flex items-start justify-between gap-3">
                <p className="truncate text-sm font-medium">{line.headsign ? `Spre ${line.headsign}` : 'Linie'}</p>
                <StatusBadge onTimePct={line.on_time_pct} observations={line.observation_count} />
              </div>
              {enough && line.on_time_pct !== null && (
                <>
                  <OnTimeMeter onTimePct={line.on_time_pct} />
                  <dl className="divide-y border-t">
                    {line.median_delay_seconds !== null && (
                      <Row label="De obicei" value={typicalDelay(line.median_delay_seconds)} />
                    )}
                    {line.p90_delay_seconds !== null && (
                      <Row label="În 9 din 10 cazuri" value={worstCaseDelay(line.p90_delay_seconds)} />
                    )}
                  </dl>
                </>
              )}
            </div>
          )
        })}
      </CardContent>
    </Card>
  )
}

// The traveller's view of a line: is it usually on time, in plain words.
// Opened from a station (atStation), it also shows the line at that station.
function LinePage({ routeId, atStation }: { routeId: string; atStation?: string }) {
  const [stats, setStats] = useState<LineStats | null>(null)
  const [patterns, setPatterns] = useState<LinePatterns | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [station, setStation] = useState<StationStats | null>(null)

  useEffect(() => {
    if (!atStation) return
    const controller = new AbortController()
    stationStats(atStation, {}, controller.signal)
      .then(setStation)
      .catch(() => {})
    return () => controller.abort()
  }, [atStation])

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([lineStats(routeId, {}, controller.signal), linePatterns(routeId, {}, controller.signal)])
      .then(([s, p]) => {
        setStats(s)
        setPatterns(p)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message === 'HTTP 404' ? 'Linia nu există.' : err.message)
      })
    return () => controller.abort()
  }, [routeId])

  if (error) {
    return (
      <div className="space-y-4">
        <BackLink />
        <ErrorMessage>{error}</ErrorMessage>
      </div>
    )
  }
  if (!stats || !patterns) return <LoadingCard />

  const worst = worstHours(patterns.hours)

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <BackLink />
        <div className="flex items-center gap-3">
          <LineBadge number={stats.short_name} color={stats.color} large />
          <div>
            <h1 className="text-xl font-semibold tracking-tight">
              {VEHICLE_LABELS[stats.vehicle_type]} {stats.short_name}
            </h1>
            <p className="text-sm text-muted-foreground">Pe toată linia · ultimele 7 zile</p>
          </div>
        </div>
      </div>

      <LineRouteMap routeId={routeId} highlightStopIds={station?.platforms.map((p) => p.stop_id)} />

      {station && <AtStationCard station={station} routeId={routeId} />}

      {stats.message ? (
        <Notice>{stats.message}</Notice>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {stats.directions.map((d) => (
            <Card key={d.direction_id ?? 'unknown'}>
              <CardHeader className="flex flex-row items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-xs text-muted-foreground">Spre</p>
                  <CardTitle className="truncate text-base">{d.headsign ?? 'destinație necunoscută'}</CardTitle>
                </div>
                <StatusBadge onTimePct={d.on_time_pct} observations={d.observation_count} />
              </CardHeader>
              <CardContent className="space-y-3">
                <OnTimeMeter onTimePct={d.on_time_pct} />
                <dl className="divide-y border-t">
                  <Row label="De obicei" value={typicalDelay(d.median_delay_seconds)} />
                  <Row label="În 9 din 10 cazuri" value={worstCaseDelay(d.p90_delay_seconds)} />
                </dl>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {!patterns.message && worst.length > 0 && (
        <Card>
          <CardHeader>
            <p className="text-xs text-muted-foreground">Cele mai mari întârzieri</p>
            <CardTitle className="text-lg tabular-nums">{worst.map(hourRange).join('   ·   ')}</CardTitle>
          </CardHeader>
          <CardContent>
            <HourStrip hours={patterns.hours} worst={worst} />
          </CardContent>
        </Card>
      )}

      <Button variant="ghost" asChild className="-ml-2.5 text-muted-foreground">
        <a href={`#/analysis/lines/${encodeURIComponent(routeId)}`}>
          <BarChart3 />
          Analiză detaliată
        </a>
      </Button>
    </div>
  )
}

export default LinePage
