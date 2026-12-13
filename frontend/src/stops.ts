import { useEffect, useState } from 'react'
import { listStops, type MapStop } from './api.ts'

// One request for the whole session: the home preview and the map share it.
let cached: Promise<MapStop[]> | null = null

export function useStops(): { stops: MapStop[] | null; error: string | null } {
  const [stops, setStops] = useState<MapStop[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    cached ??= listStops()
    cached
      .then((data) => active && setStops(data))
      .catch((err: Error) => {
        cached = null
        if (active) setError(err.message)
      })
    return () => {
      active = false
    }
  }, [])
  return { stops, error }
}
