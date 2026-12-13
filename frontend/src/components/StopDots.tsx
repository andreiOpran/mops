import { CircleMarker } from 'react-leaflet'
import type { StationPoint } from '@/api'
import { pinColors, useTheme } from '@/theme'

// Pins stay small when zoomed out (about 1 900 stations) and grow as the map zooms in.
function pinRadius(zoom: number): number {
  if (zoom <= 12) return 2
  if (zoom <= 13) return 2.75
  if (zoom <= 14) return 3.5
  return 5
}

type Props = {
  stations: StationPoint[]
  zoom: number
  selectedId?: string
  onSelect?: (station: StationPoint) => void
}

// One pin per station.
function StopDots({ stations, zoom, selectedId, onSelect }: Props) {
  const { dark } = useTheme()
  const colors = pinColors(dark)
  const radius = pinRadius(zoom)
  return (
    <>
      {stations.map((station) => {
        const active = station.station_id === selectedId
        return (
          <CircleMarker
            key={station.station_id}
            center={[station.lat, station.lon]}
            radius={active ? 7.5 : radius}
            interactive={Boolean(onSelect)}
            pathOptions={{
              color: colors.stroke,
              weight: zoom >= 14 || active ? 1.5 : 0.5,
              fillColor: active ? colors.selected : colors.fill,
              fillOpacity: 0.95,
            }}
            eventHandlers={onSelect ? { click: () => onSelect(station) } : undefined}
          />
        )
      })}
    </>
  )
}

export default StopDots
