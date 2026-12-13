import { useEffect, useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { BackLink, ErrorMessage, LoadingCard, Metric, Notice } from '@/components/common'
import { DateFields } from '@/components/fields'
import { cn } from '@/lib/utils'
import { coverage, type CollectionGap, type Coverage } from './api.ts'
import { percent, rangeError as checkRange } from './format.ts'

const TIME_ZONE = 'Europe/Bucharest'
const dayFormat = new Intl.DateTimeFormat('ro-RO', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const fullDayFormat = new Intl.DateTimeFormat('ro-RO', { dateStyle: 'full', timeZone: 'UTC' })
const dateTimeFormat = new Intl.DateTimeFormat('ro-RO', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  timeZone: TIME_ZONE,
})

// Rounded down: a day with an interruption is never shown as 100%.
function uptime(value: number): string {
  return percent(Math.floor(value * 10) / 10)
}

// The colour only repeats what the number on the tile says.
const LEVELS = [
  { from: 99, label: 'cel puțin 99%', className: 'bg-good' },
  { from: 90, label: '90–99%', className: 'bg-fair' },
  { from: 0, label: 'sub 90%', className: 'bg-poor' },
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

function DayTiles({ days }: { days: Coverage['days'] }) {
  return (
    <div className="space-y-3">
      <ol className="grid grid-cols-[repeat(auto-fill,minmax(4.25rem,1fr))] gap-1.5">
        {days.map(({ day, uptime_pct }) => (
          <li
            key={day}
            title={`${fullDayFormat.format(new Date(day))}: ${uptime_pct === null ? UNKNOWN.label : uptime(uptime_pct)}`}
            className={cn('rounded-md px-1 py-1.5 text-center', level(uptime_pct).className)}
          >
            <span className="block text-xs text-muted-foreground">{dayFormat.format(new Date(day))}</span>
            <span className="block text-sm font-medium tabular-nums">{uptime_pct === null ? '—' : uptime(uptime_pct)}</span>
          </li>
        ))}
      </ol>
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

function GapTable({ gaps }: { gaps: CollectionGap[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Început</TableHead>
          <TableHead>Sfârșit</TableHead>
          <TableHead className="text-right">Durată</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {gaps.map((gap) => (
          <TableRow key={gap.started_at}>
            <TableCell className="tabular-nums">{dateTimeFormat.format(new Date(gap.started_at))}</TableCell>
            <TableCell className="tabular-nums">{dateTimeFormat.format(new Date(gap.ended_at))}</TableCell>
            <TableCell className="text-right tabular-nums">{duration(gap.duration_seconds)}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

// When the data behind the statistics was collected, and where it is missing (US-09).
function CoveragePage() {
  const [range, setRange] = useState<{ dateFrom?: string; dateTo?: string }>({})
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
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Metric label="Zile fără întreruperi" value={`${complete.length} din ${known.length}`} />
            <Metric label="Goluri peste 5 minute" value={String(data.gaps.length)} />
            {collected_until && (
              <Metric label="Ultima colectare cunoscută" value={dateTimeFormat.format(new Date(collected_until))} />
            )}
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Colectare activă pe zile</CardTitle>
              <CardDescription>Procentul din zi în care s-au primit date cel puțin o dată pe minut</CardDescription>
            </CardHeader>
            <CardContent>
              <DayTiles days={data.days} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Goluri mai lungi de 5 minute</CardTitle>
              <CardDescription>Ora României</CardDescription>
            </CardHeader>
            <CardContent>
              {data.gaps.length > 0 ? <GapTable gaps={data.gaps} /> : <p className="text-sm">Niciun gol în acest interval.</p>}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  )
}

export default CoveragePage
