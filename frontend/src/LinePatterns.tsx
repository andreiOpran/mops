import { useEffect, useState } from 'react'
import { linePatterns, type LinePatterns as Patterns } from './api.ts'
import BarChart from './BarChart.tsx'
import { minutes } from './format.ts'

const WEEKDAYS = ['Luni', 'Marți', 'Miercuri', 'Joi', 'Vineri', 'Sâmbătă', 'Duminică']

function hh(hour: number): string {
  return `${String(hour).padStart(2, '0')}:00`
}

// US-07: mean delay of the line by hour of day and day of week, over the
// range chosen on the line page.
function LinePatterns({ routeId, range }: { routeId: string; range: { dateFrom?: string; dateTo?: string } }) {
  const [patterns, setPatterns] = useState<Patterns | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    linePatterns(routeId, range, controller.signal)
      .then((data) => {
        setPatterns(data)
        setError(null)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
    return () => controller.abort()
  }, [routeId, range])

  if (error) return <p>Eroare la tipare: {error}</p>
  if (!patterns) return <p>Se încarcă tiparele...</p>

  const peak = patterns.peak_hour === null ? null : patterns.hours[patterns.peak_hour]

  return (
    <section>
      <h3>Tipare pe ore și zile</h3>
      {patterns.message ? (
        <p>{patterns.message}</p>
      ) : (
        <>
          {peak && peak.mean_delay_seconds !== null && (
            <p>
              Ora de vârf: <strong>{hh(peak.hour)}</strong> ({minutes(peak.mean_delay_seconds)} în medie,{' '}
              {peak.observation_count.toLocaleString('ro-RO')} observații)
            </p>
          )}
          <BarChart
            title="Întârzierea medie pe ore (ora programată)"
            bars={patterns.hours.map((h) => ({
              label: `${hh(h.hour)}-${hh((h.hour + 1) % 24)}`,
              tick: h.hour % 3 === 0 ? String(h.hour) : '',
              value: h.mean_delay_seconds,
              count: h.observation_count,
              highlighted: h.hour === patterns.peak_hour,
            }))}
          />
          <BarChart
            title="Întârzierea medie pe zile ale săptămânii"
            bars={patterns.weekdays.map((d) => ({
              label: WEEKDAYS[d.weekday - 1],
              tick: WEEKDAYS[d.weekday - 1],
              value: d.mean_delay_seconds,
              count: d.observation_count,
              highlighted: false,
            }))}
          />
        </>
      )}
    </section>
  )
}

export default LinePatterns
