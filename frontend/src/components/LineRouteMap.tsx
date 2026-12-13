import { useEffect, useState } from 'react'
import 'leaflet/dist/leaflet.css'
import { CircleMarker, MapContainer, Polyline, TileLayer } from 'react-leaflet'
import type { LatLngBoundsExpression } from 'leaflet'
import { Skeleton } from '@/components/ui/skeleton'
import { linePath, type LinePath } from '@/api'
import { pinColors, useTheme } from '@/theme'

type Props = {
  routeId: string
  // The platforms of the station the traveller came from, marked on the route.
  highlightStopIds?: string[]
}

// A still, framed map of one line: its route in the line's colour, its stops,
// the two ends a little larger. The view is fitted to the route, so long and
// short lines both fill the frame. Stops are joined by straight segments (the
// timetable's street shapes are not imported).
function LineRouteMap({ routeId, highlightStopIds = [] }: Props) {
  const { dark } = useTheme()
  const [path, setPath] = useState<LinePath | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    linePath(routeId, controller.signal)
      .then(setPath)
      .catch(() => {})
    return () => controller.abort()
  }, [routeId])

  if (!path) return <Skeleton className="h-56 w-full rounded-2xl sm:h-80" />
  // A stop can be on both directions (e.g. a terminal loop): draw it once.
  const unique = <T extends { stop_id: string }>(items: T[]) => [...new Map(items.map((s) => [s.stop_id, s])).values()]
  const stops = unique(path.directions.flatMap((d) => d.stops))
  if (stops.length === 0) return null

  const color = path.color ? `#${path.color}` : '#737373'
  const pin = pinColors(dark)
  const bounds: LatLngBoundsExpression = stops.map((s) => [s.lat, s.lon])
  const ends = unique(path.directions.flatMap((d) => (d.stops.length ? [d.stops[0], d.stops[d.stops.length - 1]] : [])))
  const highlighted = stops.filter((s) => highlightStopIds.includes(s.stop_id))
  const surface = dark ? '#3a3a3a' : '#ffffff'

  return (
    <div className="h-56 overflow-hidden rounded-2xl border sm:h-80">
      <MapContainer
        key={routeId}
        bounds={bounds}
        boundsOptions={{ padding: [28, 28] }}
        zoomControl={false}
        dragging={false}
        scrollWheelZoom={false}
        doubleClickZoom={false}
        touchZoom={false}
        boxZoom={false}
        keyboard={false}
        zoomSnap={0.25}
        className="map-muted h-full w-full"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {path.directions.map((d) => (
          <Polyline
            key={d.direction_id ?? 'x'}
            positions={d.stops.map((s) => [s.lat, s.lon] as [number, number])}
            pathOptions={{ color, weight: 4, opacity: 0.85 }}
          />
        ))}
        {stops.map((s) => (
          <CircleMarker
            key={s.stop_id}
            center={[s.lat, s.lon]}
            radius={2.5}
            pathOptions={{ color, weight: 1.5, fillColor: surface, fillOpacity: 1 }}
          />
        ))}
        {ends.map((s) => (
          <CircleMarker
            key={`end-${s.stop_id}`}
            center={[s.lat, s.lon]}
            radius={5}
            pathOptions={{ color, weight: 3, fillColor: surface, fillOpacity: 1 }}
          />
        ))}
        {highlighted.map((s) => (
          <CircleMarker
            key={`here-${s.stop_id}`}
            center={[s.lat, s.lon]}
            radius={8}
            pathOptions={{ color: pin.stroke, weight: 3, fillColor: pin.fill, fillOpacity: 1 }}
          />
        ))}
      </MapContainer>
    </div>
  )
}

export default LineRouteMap
