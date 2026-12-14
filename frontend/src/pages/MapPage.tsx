import { useEffect, useState } from 'react'
import 'leaflet/dist/leaflet.css'
import { MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import { ArrowRight, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { ErrorMessage, Notice } from '@/components/common'
import SearchBox from '@/components/SearchBox'
import StopDots from '@/components/StopDots'
import { stationStats, type StationPoint, type StationStats } from '@/api'
import { useKept } from '@/navigation'
import { StationLines } from '@/pages/StationPage'
import { useStations } from '@/stations'

const BUCHAREST: [number, number] = [44.4325, 26.1039]
const STOP_ZOOM = 16

type View = { center: [number, number]; zoom: number }

function ViewWatcher({ onView }: { onView: (view: View) => void }) {
  const map = useMapEvents({
    // also after a zoom
    moveend: () => {
      const { lat, lng } = map.getCenter()
      onView({ center: [lat, lng], zoom: map.getZoom() })
    },
  })
  return null
}

function FlyTo({ stop }: { stop: StationPoint | null }) {
  const map = useMap()
  useEffect(() => {
    if (stop) map.flyTo([stop.lat, stop.lon], Math.max(map.getZoom(), STOP_ZOOM), { duration: 0.6 })
  }, [map, stop])
  return null
}

function StopPanel({ stop, onClose }: { stop: StationPoint; onClose: () => void }) {
  const [stats, setStats] = useState<StationStats | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    stationStats(stop.station_id, {}, controller.signal)
      .then(setStats)
      .catch((err: Error) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
    return () => controller.abort()
  }, [stop.station_id])

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-start gap-2 px-4 pt-4 pb-3">
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-base font-semibold">{stop.name}</h2>
          {stop.description && <p className="truncate text-sm text-muted-foreground">{stop.description}</p>}
        </div>
        <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Închide">
          <X />
        </Button>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 pb-4">
        {error && <ErrorMessage>{error}</ErrorMessage>}
        {!error && !stats && (
          <div className="space-y-2">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        )}
        {stats &&
          (stats.lines.length === 0 ? <Notice>{stats.message ?? 'Nicio linie.'}</Notice> : <StationLines stats={stats} />)}
        <Button asChild variant="outline" className="w-full">
          <a href={`#/stations/${encodeURIComponent(stop.station_id)}`}>
            Deschide stația
            <ArrowRight />
          </a>
        </Button>
      </div>
    </div>
  )
}

function MapPage() {
  const { stations, error } = useStations()
  const [selected, setSelected] = useKept<StationPoint | null>('selected', null)
  const [flyTarget, setFlyTarget] = useState<StationPoint | null>(null)
  const [view, setView] = useKept<View>('view', { center: BUCHAREST, zoom: 13 })

  function choose(stop: StationPoint) {
    setSelected(stop)
    setFlyTarget(stop)
  }

  return (
    <div className="relative h-full">
      <MapContainer center={view.center} zoom={view.zoom} preferCanvas zoomControl={false} className="map-muted h-full w-full">
        {/* OpenStreetMap tiles with their colours toned down (index.css), so the stops stand out */}
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
        />
        <ViewWatcher onView={setView} />
        <FlyTo stop={flyTarget} />
        {stations && (
          <StopDots stations={stations} zoom={view.zoom} selectedId={selected?.station_id} onSelect={setSelected} />
        )}
      </MapContainer>

      <SearchBox
        onStation={(station) => choose(station)}
        className="absolute top-3 right-3 left-3 z-[1000] md:right-auto md:w-96"
      />

      {error && (
        <div className="absolute right-3 bottom-3 left-3 z-[1000]">
          <ErrorMessage>{error}</ErrorMessage>
        </div>
      )}

      {/* the chosen stop: a bottom sheet on phones, a side panel on wider screens */}
      {selected && (
        <div className="absolute inset-x-0 bottom-0 z-[1000] flex max-h-[62%] flex-col overflow-hidden rounded-t-2xl border bg-background shadow-xl md:inset-x-auto md:top-18 md:bottom-auto md:left-3 md:max-h-[calc(100%-5.25rem)] md:w-96 md:rounded-xl">
          <div className="mx-auto mt-2 h-1 w-10 shrink-0 rounded-full bg-muted md:hidden" />
          <StopPanel key={selected.station_id} stop={selected} onClose={() => setSelected(null)} />
        </div>
      )}
    </div>
  )
}

export default MapPage
