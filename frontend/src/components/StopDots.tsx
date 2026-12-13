import { CircleMarker } from 'react-leaflet'
import type { MapStop } from '@/api'
import { pinColors, useTheme } from '@/theme'

// Pins stay small when zoomed out (thousands of stops) and grow as the map zooms in.
function pinRadius(zoom: number): number {
  if (zoom <= 12) return 2
  if (zoom <= 13) return 2.75
  if (zoom <= 14) return 3.5
  return 5
}

type Props = {
  stops: MapStop[]
  zoom: number
  selectedId?: string
  onSelect?: (stop: MapStop) => void
}

function StopDots({ stops, zoom, selectedId, onSelect }: Props) {
  const { dark } = useTheme()
  const colors = pinColors(dark)
  const radius = pinRadius(zoom)
  return (
    <>
      {stops.map((stop) => {
        const active = stop.stop_id === selectedId
        return (
          <CircleMarker
            key={stop.stop_id}
            center={[stop.lat, stop.lon]}
            radius={active ? 7.5 : radius}
            interactive={Boolean(onSelect)}
            pathOptions={{
              color: colors.stroke,
              weight: zoom >= 14 || active ? 1.5 : 0.5,
              fillColor: active ? colors.selected : colors.fill,
              fillOpacity: 0.95,
            }}
            eventHandlers={onSelect ? { click: () => onSelect(stop) } : undefined}
          />
        )
      })}
    </>
  )
}

export default StopDots
