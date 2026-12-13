import { useEffect, useState } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage, LoadingCard, Notice } from '@/components/common'
import { linePatterns, type LinePatterns as Patterns } from './api.ts'
import BarChart from './BarChart.tsx'
import { minutes } from './format.ts'

const WEEKDAYS = ['Luni', 'Marți', 'Miercuri', 'Joi', 'Vineri', 'Sâmbătă', 'Duminică']
const WEEKDAY_TICKS = ['L', 'Ma', 'Mi', 'J', 'V', 'S', 'D']

function hh(hour: number): string {
  return `${String(hour).padStart(2, '0')}:00`
}

// Mean delay of the line by hour of day and day of week, over the range
// chosen on the line page.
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

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!patterns) return <LoadingCard />

  const peak = patterns.peak_hour === null ? null : patterns.hours[patterns.peak_hour]

  return (
    <Card>
      <CardHeader>
        <CardTitle>Pe ore și zile</CardTitle>
        {peak && peak.mean_delay_seconds !== null && (
          <CardDescription>
            Ora de vârf: <span className="font-medium text-foreground">{hh(peak.hour)}</span> ·{' '}
            {minutes(peak.mean_delay_seconds)} în medie
          </CardDescription>
        )}
      </CardHeader>
      <CardContent className="space-y-6">
        {patterns.message ? (
          <Notice>{patterns.message}</Notice>
        ) : (
          <>
            <BarChart
              title="Întârzierea medie pe ore"
              bars={patterns.hours.map((h) => ({
                label: `${hh(h.hour)}-${hh((h.hour + 1) % 24)}`,
                tick: h.hour % 3 === 0 ? String(h.hour) : '',
                value: h.mean_delay_seconds,
                count: h.observation_count,
                highlighted: h.hour === patterns.peak_hour,
              }))}
            />
            <BarChart
              title="Întârzierea medie pe zile"
              bars={patterns.weekdays.map((d) => ({
                label: WEEKDAYS[d.weekday - 1],
                tick: WEEKDAY_TICKS[d.weekday - 1],
                value: d.mean_delay_seconds,
                count: d.observation_count,
                highlighted: false,
              }))}
            />
          </>
        )}
      </CardContent>
    </Card>
  )
}

export default LinePatterns
