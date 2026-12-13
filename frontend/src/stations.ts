import { useEffect, useState } from 'react'
import { listStations, type StationPoint } from './api.ts'

// One request for the whole session: the home preview and the map share it.
let cached: Promise<StationPoint[]> | null = null

export function useStations(): { stations: StationPoint[] | null; error: string | null } {
  const [stations, setStations] = useState<StationPoint[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    cached ??= listStations()
    cached
      .then((data) => active && setStations(data))
      .catch((err: Error) => {
        cached = null
        if (active) setError(err.message)
      })
    return () => {
      active = false
    }
  }, [])
  return { stations, error }
}
