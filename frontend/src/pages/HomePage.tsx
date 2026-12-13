import 'leaflet/dist/leaflet.css'
import { MapContainer, TileLayer } from 'react-leaflet'
import { Maximize2 } from 'lucide-react'
import SearchBox from '@/components/SearchBox'
import StopDots from '@/components/StopDots'
import TransitBackdrop from '@/components/TransitBackdrop'
import { useStations } from '@/stations'

const BUCHAREST: [number, number] = [44.4325, 26.1039]

// A still view of the stop map; the whole card opens the full map.
function MapPreview() {
  const { stations } = useStations()
  return (
    <a
      href="#/map"
      aria-label="Deschide harta stațiilor"
      className="group relative block h-72 overflow-hidden rounded-2xl border shadow-[0_18px_50px_-20px_rgb(0_0_0/0.25)] ring-8 ring-page/80 sm:h-96"
    >
      <MapContainer
        center={BUCHAREST}
        zoom={12}
        preferCanvas
        zoomControl={false}
        dragging={false}
        scrollWheelZoom={false}
        doubleClickZoom={false}
        touchZoom={false}
        boxZoom={false}
        keyboard={false}
        className="map-muted pointer-events-none h-full w-full"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {stations && <StopDots stations={stations} zoom={12} />}
      </MapContainer>
      <span className="absolute bottom-3 left-3 z-[1000] inline-flex items-center gap-2 rounded-lg bg-background/90 px-3 py-2 text-sm font-medium shadow-md backdrop-blur transition-colors group-hover:bg-background">
        <Maximize2 className="size-4" />
        Deschide harta
      </span>
    </a>
  )
}

function HomePage() {
  return (
    <>
      <TransitBackdrop />
      <div className="relative mx-auto max-w-3xl space-y-6 py-6 sm:py-12">
        <h1 className="text-center text-2xl font-semibold tracking-tight text-balance sm:text-4xl">
          Verifică ce întârziere are linia ta
        </h1>
        <SearchBox autoFocus />
        <MapPreview />
      </div>
    </>
  )
}

export default HomePage
