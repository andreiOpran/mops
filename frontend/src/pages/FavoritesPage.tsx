import { useEffect, useState, type ReactNode } from 'react'
import { MapPin } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ErrorMessage, LoadingCard } from '@/components/common'
import FavoriteButton from '@/components/FavoriteButton'
import { DelaySummary, StatusBadge } from '@/components/friendly'
import SearchBox from '@/components/SearchBox'
import { failure, useAccount } from '@/account'
import { VEHICLE_LABELS, type DelayStats } from '@/api'
import { useFavorites, type FavoritesDashboard } from '@/favorites'
import { MIN_OBSERVATIONS } from '@/friendly'
import LineBadge from '@/LineBadge'

function FavoriteCard({ href, badge, name, hint, stats, star }: {
  href: string
  badge: ReactNode
  name: string
  hint?: string
  stats: DelayStats
  star: ReactNode
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-2">
        <a href={href} title={hint} className="group flex min-w-0 flex-1 items-center gap-3">
          {badge}
          <div className="min-w-0 space-y-1">
            <CardTitle className="truncate text-base group-hover:underline">{name}</CardTitle>
            <StatusBadge
              onTimePct={stats.on_time_pct}
              medianSeconds={stats.median_delay_seconds}
              observations={stats.observation_count}
            />
          </div>
        </a>
        {star}
      </CardHeader>
      {stats.observation_count >= MIN_OBSERVATIONS && (
        <CardContent>
          <DelaySummary stats={stats} />
        </CardContent>
      )}
    </Card>
  )
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="px-1 text-sm font-medium text-muted-foreground">{title}</h2>
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">{children}</div>
    </section>
  )
}

function Dashboard() {
  const { authorized } = useAccount()
  const { reload } = useFavorites()
  const [data, setData] = useState<FavoritesDashboard | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let left = false
    async function load() {
      // the stars too: another device may have changed the favorites
      const [response] = await Promise.all([authorized('/api/favorites/stats'), reload()])
      if (!response.ok) throw await failure(response)
      const dashboard = (await response.json()) as FavoritesDashboard
      if (!left) setData(dashboard)
    }
    load().catch((err: Error) => {
      if (!left) setError(err.message)
    })
    return () => {
      left = true
    }
  }, [authorized, reload])

  if (error) return <ErrorMessage>{error}</ErrorMessage>
  if (!data) return <LoadingCard />
  if (data.lines.length === 0 && data.stations.length === 0) {
    return (
      <div className="max-w-2xl space-y-4">
        <p className="text-sm text-muted-foreground">
          Nu ai încă favorite. Caută o linie sau o stație, apoi apasă steaua de pe pagina ei.
        </p>
        <SearchBox />
      </div>
    )
  }

  // A card stays after its star is cleared, until the page is opened again: a
  // slip of the finger can be undone in place.
  return (
    <div className="space-y-6">
      {data.lines.length > 0 && (
        <Group title="Linii">
          {data.lines.map((line) => {
            const name = `${VEHICLE_LABELS[line.vehicle_type]} ${line.short_name}`
            return (
              <FavoriteCard
                key={line.route_id}
                href={`#/lines/${encodeURIComponent(line.route_id)}`}
                badge={<LineBadge number={line.short_name} color={line.color} large />}
                name={name}
                stats={line}
                star={<FavoriteButton kind="lines" id={line.route_id} name={name} />}
              />
            )
          })}
        </Group>
      )}
      {data.stations.length > 0 && (
        <Group title="Stații">
          {data.stations.map((station) => (
            <FavoriteCard
              key={station.station_id}
              href={`#/stations/${encodeURIComponent(station.station_id)}`}
              badge={
                <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-muted">
                  <MapPin className="size-5 text-muted-foreground" />
                </span>
              }
              name={station.name}
              hint={station.description ?? undefined}
              stats={station}
              star={<FavoriteButton kind="stations" id={station.station_id} name={station.name} />}
            />
          ))}
        </Group>
      )}
    </div>
  )
}

// The personal dashboard (US-15): how punctual the favorite lines and stations are.
function FavoritesPage() {
  const { user } = useAccount()
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Favorite</h1>
        {user && <p className="text-sm text-muted-foreground">Liniile și stațiile tale în ultimele 7 zile</p>}
      </div>
      {user === undefined && <LoadingCard />}
      {user === null && (
        <Card className="max-w-md">
          <CardHeader>
            <CardTitle className="text-base">Liniile și stațiile tale, într-un singur loc</CardTitle>
            <CardDescription>
              Intră în cont ca să salvezi favorite. Le găsești apoi pe orice dispozitiv.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild className="h-10 w-full">
              <a href="#/account">Intră în cont</a>
            </Button>
          </CardContent>
        </Card>
      )}
      {user && <Dashboard key={user.id} />}
    </div>
  )
}

export default FavoritesPage
