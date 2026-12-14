import { useEffect, useState } from 'react'
import { liveVehicles, type LiveVehicles } from '@/api'

const REFRESH_MS = 30_000

export function useLiveVehicles(): { data: LiveVehicles | null; error: string | null } {
  const [data, setData] = useState<LiveVehicles | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    let controller: AbortController | null = null
    const refresh = () => {
      controller?.abort()
      controller = new AbortController()
      liveVehicles(controller.signal)
        .then((result) => {
          if (!active) return
          setData(result)
          setError(null)
        })
        .catch((err: Error) => {
          if (active && err.name !== 'AbortError') setError('Vehiculele nu pot fi încărcate momentan.')
        })
    }
    refresh()
    const timer = window.setInterval(refresh, REFRESH_MS)
    return () => {
      active = false
      controller?.abort()
      window.clearInterval(timer)
    }
  }, [])

  return { data, error }
}
