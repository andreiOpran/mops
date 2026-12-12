import { useEffect, useState } from 'react'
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

// A label every 5 minutes, and on the open-ended last bin.
function binTick(bin: DelayBin): string {
  if (bin.from_seconds === null) return ''
  if (bin.to_seconds === null) return `${signed(bin.from_seconds / 60)}+`
  return bin.from_seconds % 300 === 0 ? signed(bin.from_seconds / 60) : ''
}

// US-08: delay histogram of the line and the early / on-time / late shares,
// over the range chosen on the line page.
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

  if (error) return <p>Eroare la distribuție: {error}</p>
  if (!distribution) return <p>Se încarcă distribuția...</p>

  const { early_pct, on_time_pct, late_pct } = distribution

  return (
    <section>
      <h3>Distribuția întârzierilor</h3>
      {distribution.message || early_pct === null || on_time_pct === null || late_pct === null ? (
        <p>{distribution.message}</p>
      ) : (
        <>
          <p>
            Mai devreme: <strong>{percent(early_pct)}</strong> · La timp: <strong>{percent(on_time_pct)}</strong> ·
            Cu întârziere: <strong>{percent(late_pct)}</strong> (din{' '}
            {distribution.observation_count.toLocaleString('ro-RO')} sosiri; la timp = între -1 min și +3 min față de
            orar)
          </p>
          <BarChart
            title="Sosiri pe minute de întârziere (% din total)"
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
          <p>Barele albastre: intervalul „la timp” (-1 … +3 min).</p>
        </>
      )}
    </section>
  )
}

export default LineDistribution
