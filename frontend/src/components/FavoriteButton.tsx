import { useState } from 'react'
import { Star } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { useAccount } from '@/account'
import { useFavorites, type FavoriteKind } from '@/favorites'
import { cn } from '@/lib/utils'

// The star of a line or station: filled when it is a favorite. Without an
// account it leads to the login page.
function FavoriteButton({ kind, id, name, className }: {
  kind: FavoriteKind
  id: string
  name: string
  className?: string
}) {
  const { user } = useAccount()
  const { favorites, toggle } = useFavorites()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (user === null) {
    const label = 'Intră în cont ca să salvezi favorite'
    return (
      <Button variant="ghost" size="icon" asChild className={className}>
        <a href="#/account" aria-label={label} title={label}>
          <Star className="size-5" />
        </a>
      </Button>
    )
  }

  const saved = favorites?.[kind].includes(id) ?? false
  const label = saved ? `Elimină ${name} din favorite` : `Adaugă ${name} la favorite`

  async function onClick() {
    setBusy(true)
    setError(null)
    try {
      await toggle(kind, id)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={cn('relative shrink-0', className)}>
      <Button
        variant="ghost"
        size="icon"
        onClick={onClick}
        disabled={busy || !favorites}
        aria-pressed={saved}
        aria-label={label}
        title={label}
      >
        <Star className={cn('size-5', saved && 'fill-current')} />
      </Button>
      {error && (
        <p
          role="alert"
          // above the Leaflet map of the line page, whose layers go up to 1000
          className="absolute top-full right-0 z-[1050] mt-1 w-56 rounded-md border bg-popover px-3 py-2 text-sm text-destructive shadow-md"
        >
          {error}
        </p>
      )}
    </div>
  )
}

export default FavoriteButton
