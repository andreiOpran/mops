import { CircleMarker, Popup } from 'react-leaflet'
import LineBadge from '@/LineBadge'
import type { LiveVehicle, LiveVehicleStatus } from '@/api'

const STATUS_COLORS: Record<LiveVehicleStatus, string> = {
  on_time: '#16a34a',
  minor_delay: '#f59e0b',
  major_delay: '#dc2626',
  unknown: '#6b7280',
}

const STATUS_LABELS: Record<LiveVehicleStatus, string> = {
  on_time: 'La timp',
  minor_delay: 'Întârziere mică',
  major_delay: 'Întârziere mare',
  unknown: 'Întârziere indisponibilă',
}

function delayText(vehicle: LiveVehicle): string {
  if (vehicle.delay_seconds === null) return STATUS_LABELS.unknown
  if (vehicle.delay_seconds <= 0) return `${Math.round(Math.abs(vehicle.delay_seconds) / 60)} min mai devreme · ${STATUS_LABELS.on_time}`
  return `${Math.round(vehicle.delay_seconds / 60)} min · ${STATUS_LABELS[vehicle.status]}`
}

function LiveVehicleMarkers({ vehicles }: { vehicles: LiveVehicle[] }) {
  return (
    <>
      {vehicles.map((vehicle) => (
        <CircleMarker
          key={`${vehicle.route_id}-${vehicle.vehicle_id}`}
          center={[vehicle.latitude, vehicle.longitude]}
          radius={9}
          pathOptions={{
            color: '#ffffff',
            weight: 2,
            fillColor: STATUS_COLORS[vehicle.status],
            fillOpacity: 1,
          }}
        >
          <Popup>
            <div className="min-w-44 space-y-2">
              <div className="flex items-center gap-2">
                <LineBadge number={vehicle.short_name} color={vehicle.color} />
                <span className="font-medium">{vehicle.headsign ? `Spre ${vehicle.headsign}` : 'Direcție necunoscută'}</span>
              </div>
              <p className="text-sm">
                <span className="font-medium">Următoarea stație: </span>
                {vehicle.next_stop ?? 'Indisponibilă'}
              </p>
              <p className="text-sm">
                <span className="font-medium">Întârziere: </span>
                {delayText(vehicle)}
              </p>
            </div>
          </Popup>
        </CircleMarker>
      ))}
    </>
  )
}

export default LiveVehicleMarkers
