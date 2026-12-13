import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { failure, useAccount } from '@/account'
import { FavoritesContext, type FavoriteKind, type Favorites, type FavoritesState } from '@/favorites'

// Loads the favorites of the account once it is known, for the star buttons.
function FavoritesProvider({ children }: { children: ReactNode }) {
  const { user, authorized } = useAccount()
  const userId = user?.id
  // Kept with their owner: after a change of account the old ones do not show.
  const [loaded, setLoaded] = useState<{ owner: number; favorites: Favorites } | null>(null)
  const favorites = loaded && loaded.owner === userId ? loaded.favorites : null

  const fetchFavorites = useCallback(
    async (owner: number) => {
      const response = await authorized('/api/favorites')
      if (!response.ok) throw await failure(response)
      return { owner, favorites: (await response.json()) as Favorites }
    },
    [authorized],
  )

  useEffect(() => {
    if (userId === undefined) return
    fetchFavorites(userId)
      .then(setLoaded)
      // the star buttons stay disabled; the favorites page shows its own error
      .catch(() => {})
  }, [userId, fetchFavorites])

  const reload = useCallback(async () => {
    if (userId !== undefined) setLoaded(await fetchFavorites(userId))
  }, [userId, fetchFavorites])

  const toggle = useCallback(
    async (kind: FavoriteKind, id: string) => {
      const remove = favorites?.[kind].includes(id)
      const response = await authorized(`/api/favorites/${kind}/${encodeURIComponent(id)}`, {
        method: remove ? 'DELETE' : 'PUT',
      })
      if (!response.ok) throw await failure(response)
      setLoaded((current) => {
        if (!current) return current
        const others = current.favorites[kind].filter((other) => other !== id)
        return { ...current, favorites: { ...current.favorites, [kind]: remove ? others : [...others, id] } }
      })
    },
    [favorites, authorized],
  )

  const value = useMemo<FavoritesState>(() => ({ favorites, toggle, reload }), [favorites, toggle, reload])
  return <FavoritesContext.Provider value={value}>{children}</FavoritesContext.Provider>
}

export default FavoritesProvider
