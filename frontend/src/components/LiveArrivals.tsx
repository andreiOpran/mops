import { useEffect, useState } from 'react'
import { AlertCircle, Clock3, Radio } from 'lucide-react'
import { Card } from '@/components/ui/card'
import { Notice } from '@/components/common'
import LineBadge from '@/LineBadge'
import { liveStationArrivals, type LiveStationArrivals as LiveArrivalsData } from '@/api'

const REFRESH_MS = 30_000

function clock(value: string) {
  return new Intl.DateTimeFormat('ro-RO', { hour: '2-digit', minute: '2-digit' }).format(new Date(value))
}

function delay(value: number) {
  if (Math.abs(value) < 60) return 'la timp'
  const minutes = Math.round(Math.abs(value) / 60)
  return value < 0 ? `${minutes} min mai devreme` : `${minutes} min întârziere`
}

function LiveArrivals({ stationId }: { stationId: string }) {
  const [data, setData] = useState<LiveArrivalsData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    let controller: AbortController | null = null
    const refresh = () => {
      controller?.abort()
      controller = new AbortController()
      liveStationArrivals(stationId, controller.signal)
        .then((result) => {
          if (!active) return
          setData(result)
          setError(null)
        })
        .catch((err: Error) => {
          if (active && err.name !== 'AbortError') setError('Sosirile nu pot fi încărcate momentan.')
        })
    }
    refresh()
    const timer = window.setInterval(refresh, REFRESH_MS)
    return () => {
      active = false
      controller?.abort()
      window.clearInterval(timer)
    }
  }, [stationId])

  return (
    <section className="space-y-2" aria-live="polite">
      <div className="flex items-center justify-between px-1">
        <h2 className="text-sm font-medium">Sosiri în timp real</h2>
        <span className="flex items-center gap-1 text-xs text-muted-foreground">
          <Radio className="size-3.5" />
          Actualizare la 30 s
        </span>
      </div>
      {error && <Notice>{error}</Notice>}
      {!data && !error && <p className="px-1 text-sm text-muted-foreground">Se încarcă sosirile…</p>}
      {data && (
        <>
          {data.mode === 'schedule' && (
            <Notice>{data.message ?? 'Datele live nu sunt disponibile; se afișează doar orarul.'}</Notice>
          )}
          {data.arrivals.length === 0 ? (
            <Notice>Nu sunt sosiri în următoarele 90 de minute.</Notice>
          ) : (
            <Card className="gap-0 py-0">
              <ul className="divide-y">
                {data.arrivals.map((arrival, index) => (
                  <li key={`${arrival.route_id}-${arrival.direction_id}-${arrival.stop_id}-${arrival.scheduled_at}-${index}`}>
                    <div className="flex min-h-16 items-center gap-3 px-4 py-3">
                      <LineBadge number={arrival.short_name} color={arrival.color} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-medium">{arrival.headsign ? `Spre ${arrival.headsign}` : 'Destinație indisponibilă'}</div>
                        <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
                          <span>Programat {clock(arrival.scheduled_at)}</span>
                          <span>Estimat {clock(arrival.estimated_at)}</span>
                        </div>
                      </div>
                      <span className={`flex shrink-0 items-center gap-1 text-xs font-medium ${arrival.status === 'late' ? 'text-poor-foreground' : arrival.status === 'early' ? 'text-fair-foreground' : 'text-good-foreground'}`}>
                        {arrival.status === 'late' ? <AlertCircle className="size-3.5" /> : <Clock3 className="size-3.5" />}
                        {arrival.source === 'schedule' ? 'Orar' : delay(arrival.delay_seconds)}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {data.mode === 'realtime' && data.updated_at && (
            <p className="px-1 text-xs text-muted-foreground">Feed actualizat la {clock(data.updated_at)}.</p>
          )}
        </>
      )}
    </section>
  )
}

export default LiveArrivals
