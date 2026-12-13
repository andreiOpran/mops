import { useEffect, useState } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage, LoadingCard, Metric, Notice } from '@/components/common'
import { lineDistribution, type DelayBin, type LineDistribution as Distribution } from './api.ts'
import BarChart from './BarChart.tsx'
import { percent } from './format.ts'

// On time: delay from -1 min to +3 min (backend app/transit.py).
const ON_TIME_FROM = -60
const ON_TIME_TO = 180

function signed(minute: number): string {
  return minute > 0 ? `+${minute}` : String(minute)
}

// "-1 … 0 min", "< -10 min", "≥ +30 min"
function binLabel(bin: DelayBin): string {
  if (bin.from_seconds === null) return `< ${signed((bin.to_seconds ?? 0) / 60)} min`
  if (bin.to_seconds === null) return `≥ ${signed(bin.from_seconds / 60)} min`
  return `${signed(bin.from_seconds / 60)} … ${signed(bin.to_seconds / 60)} min`
}

// A label every 10 minutes, and on the open-ended last bin.
function binTick(bin: DelayBin): string {
  if (bin.from_seconds === null) return ''
  if (bin.to_seconds === null) return `${signed(bin.from_seconds / 60)}+`
  return bin.from_seconds % 600 === 0 ? signed(bin.from_seconds / 60) : ''
}

// Delay histogram of the line and the early / on-time / late shares, over the
// range chosen on the line page.
function LineDistribution({ routeId, range }: { routeId: string; range: { dateFrom?: string; dateTo?: string } }) {
  const [distribution, setDistribution] = useState<Distribution | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    lineDistribution(routeId, range, controller.signal)
      .then((data) => {
        setDistribution(data)
        setError(null)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
    return () => controller.abort()
  }, [routeId, range])

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!distribution) return <LoadingCard />

  const { early_pct, on_time_pct, late_pct } = distribution

  return (
    <Card>
      <CardHeader>
        <CardTitle>Distribuția întârzierilor</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {distribution.message || early_pct === null || on_time_pct === null || late_pct === null ? (
          <Notice>{distribution.message}</Notice>
        ) : (
          <>
            <div className="grid grid-cols-3 gap-2">
              <Metric label="Mai devreme" value={percent(early_pct)} />
              <Metric label="La timp" value={percent(on_time_pct)} />
              <Metric label="Întârziate" value={percent(late_pct)} />
            </div>
            <BarChart
              title="Sosiri pe minute de întârziere (%)"
              valueLabel="Sosiri (%)"
              format={percent}
              bars={distribution.bins.map((bin) => ({
                label: binLabel(bin),
                tick: binTick(bin),
                value: bin.pct,
                count: bin.count,
                // whole bins inside the on-time window: -1 … +3 min
                highlighted:
                  bin.from_seconds !== null &&
                  bin.to_seconds !== null &&
                  bin.from_seconds >= ON_TIME_FROM &&
                  bin.to_seconds <= ON_TIME_TO,
              }))}
            />
          </>
        )}
      </CardContent>
    </Card>
  )
}

export default LineDistribution
