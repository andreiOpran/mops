import { useEffect, useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { BackLink, ErrorMessage, LoadingCard, Metric, Notice } from '@/components/common'
import { DateFields } from '@/components/fields'
import { cn } from '@/lib/utils'
import { useKept } from '@/navigation'
import { coverage, type CollectionGap, type Coverage } from './api.ts'
import { percent, rangeError as checkRange } from './format.ts'

const TIME_ZONE = 'Europe/Bucharest'
const WEEKDAYS = ['L', 'Ma', 'Mi', 'J', 'V', 'S', 'D']
const dayFormat = new Intl.DateTimeFormat('ro-RO', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const fullDayFormat = new Intl.DateTimeFormat('ro-RO', { dateStyle: 'full', timeZone: 'UTC' })
const dateTimeFormat = new Intl.DateTimeFormat('ro-RO', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: TIME_ZONE,
})
const timeFormat = new Intl.DateTimeFormat('ro-RO', { hour: '2-digit', minute: '2-digit', timeZone: TIME_ZONE })

// Rounded down: a day with an interruption is never shown as 100%.
function uptime(value: number): string {
  return percent(Math.floor(value * 10) / 10)
}

// Colour marks only the exceptions, as in the hourly charts. The number on the
// day says the same thing, so nothing depends on colour alone.
const LEVELS = [
  { from: 100, label: 'fără întreruperi', className: 'bg-muted/60' },
  { from: 99, label: 'cel puțin 99%', className: 'bg-good text-good-foreground' },
  { from: 90, label: '90–99%', className: 'bg-fair text-fair-foreground' },
  { from: 0, label: 'sub 90%', className: 'bg-poor text-poor-foreground' },
]
const UNKNOWN = { label: 'fără informații', className: 'border border-dashed text-muted-foreground' }

function level(value: number | null) {
  return value === null ? UNKNOWN : (LEVELS.find((l) => value >= l.from) ?? UNKNOWN)
}

// "14 min 45 s", "2 h 5 min"
function duration(seconds: number): string {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (hours > 0) return minutes > 0 ? `${hours} h ${minutes} min` : `${hours} h`
  return seconds % 60 > 0 ? `${minutes} min ${seconds % 60} s` : `${minutes} min`
}

// Monday = 0
function weekday(day: string): number {
  return (new Date(day).getUTCDay() + 6) % 7
}

// One row per week. The month is written on the first day shown and on the 1st.
function Calendar({ days }: { days: Coverage['days'] }) {
  return (
    <div className="space-y-3">
      <div>
        <div aria-hidden className="mb-1 grid grid-cols-7 gap-1 text-center text-[11px] text-muted-foreground sm:text-left">
          {WEEKDAYS.map((name) => (
            <span key={name} className="sm:px-2.5">
              {name}
            </span>
          ))}
        </div>
        <ol className="grid grid-cols-7 gap-1">
          {days.map(({ day, uptime_pct }, i) => {
            const description = `${fullDayFormat.format(new Date(day))}: ${uptime_pct === null ? UNKNOWN.label : uptime(uptime_pct)}`
            return (
              <li
                key={day}
                title={description}
                style={i === 0 ? { gridColumnStart: weekday(day) + 1 } : undefined}
                className={cn(
                  'flex h-11 flex-col items-center justify-center rounded-md text-[11px] tabular-nums',
                  'sm:h-9 sm:flex-row sm:justify-between sm:px-2.5 sm:text-xs',
                  level(uptime_pct).className,
                )}
              >
                <span className="sr-only">{description}</span>
                <span aria-hidden className="whitespace-nowrap">
                  {i === 0 || day.endsWith('-01') ? dayFormat.format(new Date(day)) : Number(day.slice(8))}
                </span>
                {uptime_pct !== null && uptime_pct < 100 && (
                  <span aria-hidden className="font-medium">
                    {uptime(uptime_pct)}
                  </span>
                )}
              </li>
            )
          })}
        </ol>
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {[...LEVELS, UNKNOWN].map((l) => (
          <li key={l.label} className="flex items-center gap-1.5">
            <span className={cn('size-3 rounded-sm border border-foreground/25', l.className)} />
            {l.label}
          </li>
        ))}
      </ul>
    </div>
  )
}

// The gaps under the day they started on, so the date is written once.
function GapList({ gaps }: { gaps: CollectionGap[] }) {
  // ISO times in Bucharest: the first 10 characters are the day
  const byDay = new Map<string, CollectionGap[]>()
  for (const gap of gaps) {
    const day = gap.started_at.slice(0, 10)
    byDay.set(day, [...(byDay.get(day) ?? []), gap])
  }
  return (
    <div className="space-y-5">
      {[...byDay].map(([day, dayGaps]) => (
        <section key={day}>
          <div className="flex items-baseline justify-between gap-4 border-b pb-2 font-medium">
            <h3 className="first-letter:uppercase">{fullDayFormat.format(new Date(day))}</h3>
            <span className="shrink-0 tabular-nums">
              {duration(dayGaps.reduce((sum, gap) => sum + gap.duration_seconds, 0))} în total
            </span>
          </div>
          <ul className="divide-y">
            {dayGaps.map((gap) => {
              const sameDay = gap.ended_at.slice(0, 10) === day
              return (
                <li key={gap.started_at} className="flex justify-between gap-4 py-2 tabular-nums">
                  <span className="text-muted-foreground">
                    {timeFormat.format(new Date(gap.started_at))}–
                    {(sameDay ? timeFormat : dateTimeFormat).format(new Date(gap.ended_at))}
                  </span>
                  <span>{duration(gap.duration_seconds)}</span>
                </li>
              )
            })}
          </ul>
        </section>
      ))}
    </div>
  )
}

// When the data behind the statistics was collected, and where it is missing (US-09).
function CoveragePage() {
  const [range, setRange] = useKept<{ dateFrom?: string; dateTo?: string }>('range', {})
  const [data, setData] = useState<Coverage | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rangeError, setRangeError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    coverage(range, controller.signal)
      .then((result) => {
        setData(result)
        setError(null)
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
    return () => controller.abort()
  }, [range])

  function show(dateFrom: string, dateTo: string) {
    const problem = checkRange(dateFrom, dateTo)
    setRangeError(problem)
    if (!problem) setRange({ dateFrom, dateTo })
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    show(String(form.get('date_from')), String(form.get('date_to')))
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

  const { collected_from, collected_until } = data
  const known = data.days.filter((d) => d.uptime_pct !== null)
  const complete = known.filter((d) => d.uptime_pct === 100)

  return (
    <div className="space-y-4">
      <BackLink href="#/analysis" />
      <div>
        <h1 className="text-xl font-semibold">Acoperirea datelor</h1>
        <p className="text-sm text-muted-foreground">
          Cât timp a funcționat colectarea pozițiilor vehiculelor. În goluri, sosirile lipsesc din statistici.
        </p>
      </div>

      <Card size="sm">
        <CardContent>
          {/* key: reset the inputs to the range the server actually used */}
          <form
            onSubmit={onSubmit}
            key={`${data.date_from}/${data.date_to}`}
            className="grid grid-cols-2 items-end gap-3 sm:grid-cols-[1fr_1fr_auto_auto]"
          >
            <DateFields dateFrom={data.date_from} dateTo={data.date_to} />
            <Button type="submit" className="h-10">
              Afișează
            </Button>
            {collected_from && collected_until && (
              <Button
                type="button"
                variant="outline"
                className="h-10"
                // ISO times in Bucharest: the first 10 characters are the day
                onClick={() => show(collected_from.slice(0, 10), collected_until.slice(0, 10))}
              >
                Toată perioada
              </Button>
            )}
          </form>
          {rangeError && <p className="mt-2 text-sm text-destructive">{rangeError}</p>}
        </CardContent>
      </Card>

      {data.message ? (
        <Notice>{data.message}</Notice>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Colectare pe zile</CardTitle>
              <CardDescription>Cât din zi s-au primit date cel puțin o dată pe minut</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                <Metric label="Zile fără întreruperi" value={`${complete.length} din ${known.length}`} />
                <Metric label="Goluri peste 5 minute" value={String(data.gaps.length)} />
                {collected_until && (
                  <div className="col-span-2 sm:col-span-1">
                    <Metric label="Ultima colectare cunoscută" value={dateTimeFormat.format(new Date(collected_until))} />
                  </div>
                )}
              </div>
              <Calendar days={data.days} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Goluri mai lungi de 5 minute</CardTitle>
              <CardDescription>Ora României</CardDescription>
            </CardHeader>
            <CardContent>
              {data.gaps.length > 0 ? <GapList gaps={data.gaps} /> : <p>Niciun gol în acest interval.</p>}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}

export default CoveragePage
