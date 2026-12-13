import { useEffect, useRef, useState } from 'react'
import { MapPin, Search as SearchIcon, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { search, VEHICLE_LABELS, type SearchResponse, type StationPoint } from '@/api'
import LineBadge from '@/LineBadge'

type Props = {
  // Picking a station: by default opens its page; the map flies to it instead.
  onStation?: (station: StationPoint) => void
  className?: string
  autoFocus?: boolean
}

// Search box with the results in a dropdown under it.
function SearchBox({ onStation, className, autoFocus }: Props) {
  const [query, setQuery] = useState('')
  const [result, setResult] = useState<SearchResponse | null>(null)
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const q = query.trim()
    if (!q) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      search(q, controller.signal)
        .then(setResult)
        .catch(() => {})
    }, 200)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const shown = query.trim() && open ? result : null
  const empty = shown && shown.lines.length === 0 && shown.stations.length === 0

  function pickStation(station: StationPoint) {
    setOpen(false)
    if (onStation) {
      setQuery(station.name)
      onStation(station)
    } else {
      window.location.hash = `#/stations/${encodeURIComponent(station.station_id)}`
    }
  }

  return (
    <div ref={root} className={cn('relative', className)}>
      <div className="relative">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-3.5 size-4.5 -translate-y-1/2 text-muted-foreground" />
        <input
          type="search"
          aria-label="Caută o linie sau o stație"
          placeholder="Caută o linie sau o stație"
          value={query}
          autoFocus={autoFocus}
          onChange={(event) => {
            setQuery(event.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={(event) => event.key === 'Escape' && setOpen(false)}
          className="h-12 w-full rounded-xl border bg-background pr-10 pl-10 text-base shadow-xs outline-none transition-shadow placeholder:text-muted-foreground focus:border-ring focus:ring-2 focus:ring-ring/20 [&::-webkit-search-cancel-button]:hidden"
        />
        {query && (
          <button
            type="button"
            aria-label="Șterge"
            onClick={() => {
              setQuery('')
              setResult(null)
            }}
            className="absolute top-1/2 right-3 -translate-y-1/2 rounded-md p-1 text-muted-foreground hover:bg-muted"
          >
            <X className="size-4" />
          </button>
        )}
      </div>

      {shown && (
        <div className="absolute inset-x-0 top-full z-[1200] mt-2 max-h-[min(60vh,28rem)] overflow-y-auto rounded-xl border bg-popover py-1.5 shadow-lg">
          {empty && <p className="px-4 py-3 text-sm text-muted-foreground">Niciun rezultat.</p>}
          {shown.lines.length > 0 && <p className="px-4 pt-2 pb-1 text-xs font-medium text-muted-foreground">Linii</p>}
          {shown.lines.map((line) => (
            <a
              key={line.route_id}
              href={`#/lines/${encodeURIComponent(line.route_id)}`}
              onClick={() => setOpen(false)}
              className="flex items-center gap-3 px-4 py-2.5 hover:bg-muted"
            >
              <LineBadge number={line.short_name} color={line.color} />
              <span className="min-w-0">
                <span className="block text-sm font-medium">{VEHICLE_LABELS[line.vehicle_type]}</span>
                {line.termini.length > 0 && (
                  <span className="block truncate text-xs text-muted-foreground">{line.termini.join(' – ')}</span>
                )}
              </span>
            </a>
          ))}
          {shown.stations.length > 0 && <p className="px-4 pt-3 pb-1 text-xs font-medium text-muted-foreground">Stații</p>}
          {shown.stations.map((station) => (
            <button
              key={station.station_id}
              type="button"
              onClick={() => pickStation(station)}
              className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-muted"
            >
              <span className="flex size-7 shrink-0 items-center justify-center rounded-md bg-muted">
                <MapPin className="size-4 text-muted-foreground" />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-medium">{station.name}</span>
                <span className="block truncate text-xs text-muted-foreground">
                  {[station.description, station.platform_count > 1 ? `${station.platform_count} peroane` : null]
                    .filter(Boolean)
                    .join(' · ')}
                </span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export default SearchBox
