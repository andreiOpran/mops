import { useEffect, useState, type FormEvent } from 'react'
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

function StatCells({ stats }: { stats: DelayStats }) {
  const value = (seconds: number | null) => (seconds === null ? '—' : minutes(seconds))
  return (
    <>
      <td>{stats.observation_count.toLocaleString('ro-RO')}</td>
      <td>{value(stats.mean_delay_seconds)}</td>
      <td>{value(stats.median_delay_seconds)}</td>
      <td>{value(stats.p90_delay_seconds)}</td>
      <td>{stats.on_time_pct === null ? '—' : percent(stats.on_time_pct)}</td>
    </>
  )
}

function StopStatsPage({ stopId }: { stopId: string }) {
  const [query, setQuery] = useState<StopStatsQuery>({})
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
    setQuery((current) => ({ dateFrom: current.dateFrom, dateTo: current.dateTo }))
  }

  const back = <a href="#/">← Înapoi</a>

  if (error) {
    return (
      <section>
        {back}
        <p>Eroare: {error}</p>
      </section>
    )
  }
  if (!stats) return <p>Se încarcă...</p>

  return (
    <section>
      {back}
      <h2>{stats.name}</h2>
      {stats.description && <p>{stats.description}</p>}

      {/* key: reset the inputs to what the server actually used */}
      <form onSubmit={onSubmit} key={`${stats.date_from}/${stats.date_to}/${stats.time_from}/${stats.time_to}`}>
        <label>
          De la
          <input type="date" name="date_from" defaultValue={stats.date_from} required />
        </label>
        <label>
          Până la
          <input type="date" name="date_to" defaultValue={stats.date_to} required />
        </label>
        <label>
          Între orele
          <input type="time" name="time_from" defaultValue={hhmm(stats.time_from)} />
        </label>
        <label>
          și
          <input type="time" name="time_to" defaultValue={hhmm(stats.time_to)} />
        </label>
        <button type="submit">Afișează</button>
        <button type="button" onClick={allDay} disabled={stats.time_from === null}>
          Toată ziua
        </button>
      </form>
      {formError && <p>{formError}</p>}
      <p>
        <a href={exportUrl({ stopId: stats.stop_id, dateFrom: stats.date_from, dateTo: stats.date_to })} download>
          Exportă sosirile în CSV
        </a>{' '}
        (toate liniile, toată ziua: exportul nu folosește intervalul orar)
      </p>
      <p>
        {stats.time_from
          ? `Sosiri programate între ${hhmm(stats.time_from)} și ${hhmm(stats.time_to)}.`
          : 'Sosiri din toată ziua.'}
      </p>

      {stats.message && <p>{stats.message}</p>}
      <table>
        <thead>
          <tr>
            <th>Linie</th>
            <th>Sens</th>
            <th>Observații</th>
            <th>Medie</th>
            <th>Mediană</th>
            <th>Percentila 90</th>
            <th>La timp</th>
            <th>Export</th>
          </tr>
        </thead>
        <tbody>
          {stats.lines.map((line) => (
            <tr key={line.route_id}>
              <td>
                <a href={`#/lines/${encodeURIComponent(line.route_id)}`}>
                  <LineBadge number={line.short_name} color={line.color} /> {VEHICLE_LABELS[line.vehicle_type]}
                </a>
              </td>
              <td>{line.headsign ?? 'necunoscut'}</td>
              <StatCells stats={line} />
              <td>
                <a
                  href={exportUrl({
                    routeId: line.route_id,
                    stopId: stats.stop_id,
                    dateFrom: stats.date_from,
                    dateTo: stats.date_to,
                  })}
                  download
                >
                  CSV
                </a>
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th colSpan={2}>Total</th>
            <StatCells stats={stats.total} />
            <td />
          </tr>
        </tfoot>
      </table>
    </section>
  )
}

export default StopStatsPage
