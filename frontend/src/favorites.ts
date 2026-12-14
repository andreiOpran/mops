// The favorites of the logged-in account (US-15): shared state and types.
import { createContext, useContext } from 'react'
import type { DelayStats, VehicleType } from '@/api'

export type FavoriteKind = 'lines' | 'stations'

// route_ids and station_ids, in the order they were added
export type Favorites = Record<FavoriteKind, string[]>

export type FavoriteLine = DelayStats & {
  route_id: string
  short_name: string
  vehicle_type: VehicleType
  color: string | null
}

export type FavoriteStation = DelayStats & { station_id: string; name: string; description: string | null }

export type FavoritesDashboard = {
  date_from: string
  date_to: string
  lines: FavoriteLine[]
  stations: FavoriteStation[]
}

export type FavoritesState = {
  // null: not logged in, or still loading
  favorites: Favorites | null
  // Adds or removes; throws with the reason when the server refuses.
  toggle: (kind: FavoriteKind, id: string) => Promise<void>
  // Reads them again: another device may have changed them.
  reload: () => Promise<void>
}

export const FavoritesContext = createContext<FavoritesState>({
  favorites: null,
  toggle: async () => {},
  reload: async () => {},
})

export function useFavorites(): FavoritesState {
  return useContext(FavoritesContext)
}
