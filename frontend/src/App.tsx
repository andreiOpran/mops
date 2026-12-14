import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { BarChart3, BusFront, CalendarCheck, ChevronRight, House, ListOrdered, Map as MapIcon, Moon, Star, Sun, UserRound, type LucideIcon } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import { ThemeContext } from '@/theme'
import CoveragePage from './CoveragePage.tsx'
import LineStatsPage from './LineStatsPage.tsx'
import RankingsPage from './RankingsPage.tsx'
import Search from './Search.tsx'
import StopStatsPage from './StopStatsPage.tsx'
import AccountProvider from './components/AccountProvider.tsx'
import FavoritesProvider from './components/FavoritesProvider.tsx'
import AccountPage from './pages/AccountPage.tsx'
import FavoritesPage from './pages/FavoritesPage.tsx'
import HomePage from './pages/HomePage.tsx'
import LinePage from './pages/LinePage.tsx'
import MapPage from './pages/MapPage.tsx'
import StationPage from './pages/StationPage.tsx'
import { useKeptScroll } from './navigation.ts'

// Hash routing.
//   #/                      home: intro and search
//   #/map                   map of all stops
//   #/lines/<id>, #/stations/<id>                  traveller view, plain words
//   #/lines/<id>/at/<station>                       a line, opened from a station
//   #/analysis, #/analysis/lines/<id>, #/analysis/stops/<id>   detailed statistics
//   #/analysis/coverage                        when the data was collected
//   #/analysis/rankings                        the most delayed lines and stations
//   #/favorites             the favorite lines and stations of the account
//   #/account               sign up / log in, or the account
function useHash(): string {
  const [hash, setHash] = useState(window.location.hash || '#/')
  useEffect(() => {
    const onChange = () => setHash(window.location.hash || '#/')
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return hash
}

type Section = 'home' | 'map' | 'analysis' | 'favorites' | 'account'

const NAV: { section: Section; href: string; label: string; icon: LucideIcon }[] = [
  { section: 'home', href: '#/', label: 'Acasă', icon: House },
  { section: 'map', href: '#/map', label: 'Hartă', icon: MapIcon },
  { section: 'analysis', href: '#/analysis', label: 'Analiză', icon: BarChart3 },
  { section: 'favorites', href: '#/favorites', label: 'Favorite', icon: Star },
  { section: 'account', href: '#/account', label: 'Cont', icon: UserRound },
]

// A damaged address ("%" cut in half) is an unknown line or station, not a crash.
function decode(id: string): string {
  try {
    return decodeURIComponent(id)
  } catch {
    return id
  }
}

function route(hash: string): { section: Section; page: ReactNode; fullBleed?: boolean } {
  const match = (pattern: RegExp) => {
    const m = pattern.exec(hash)
    return m ? decode(m[1]) : null
  }
  let id: string | null
  if ((id = match(/^#\/analysis\/lines\/([^/]+)$/)))
    return { section: 'analysis', page: <LineStatsPage key={id} routeId={id} /> }
  if ((id = match(/^#\/analysis\/stops\/([^/]+)$/)))
    return { section: 'analysis', page: <StopStatsPage key={id} stopId={id} /> }
  if (hash === '#/analysis/coverage') return { section: 'analysis', page: <CoveragePage /> }
  if (hash === '#/analysis/rankings') return { section: 'analysis', page: <RankingsPage /> }
  if (hash.startsWith('#/analysis')) {
    return {
      section: 'analysis',
      page: (
        <div className="space-y-4">
          <h1 className="text-xl font-semibold">Analiză detaliată</h1>
          <Search base="/analysis" />
          <Card className="gap-0 divide-y py-0">
            <a
              href="#/analysis/rankings"
              className="flex min-h-14 items-center gap-3 px-4 py-3 hover:bg-muted/60 active:bg-muted"
            >
              <ListOrdered className="size-5 shrink-0 text-muted-foreground" />
              <div className="min-w-0">
                <div className="font-medium">Clasamente</div>
                <div className="text-sm text-muted-foreground">Liniile și stațiile cu cele mai mari întârzieri</div>
              </div>
              <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground" />
            </a>
            <a
              href="#/analysis/coverage"
              className="flex min-h-14 items-center gap-3 px-4 py-3 hover:bg-muted/60 active:bg-muted"
            >
              <CalendarCheck className="size-5 shrink-0 text-muted-foreground" />
              <div className="min-w-0">
                <div className="font-medium">Acoperirea datelor</div>
                <div className="text-sm text-muted-foreground">Când au fost colectate datele și ce goluri există</div>
              </div>
              <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground" />
            </a>
          </Card>
        </div>
      ),
    }
  }
  const atStop = /^#\/lines\/([^/]+)\/at\/([^/]+)$/.exec(hash)
  if (atStop) {
    const [routeId, stopId] = [decode(atStop[1]), decode(atStop[2])]
    return { section: 'home', page: <LinePage key={`${routeId}@${stopId}`} routeId={routeId} atStation={stopId} /> }
  }
  if ((id = match(/^#\/lines\/([^/]+)$/))) return { section: 'home', page: <LinePage key={id} routeId={id} /> }
  if ((id = match(/^#\/stations\/([^/]+)$/))) return { section: 'home', page: <StationPage key={id} stationId={id} /> }
  // a single platform: its detailed analysis
  if ((id = match(/^#\/stops\/([^/]+)$/))) return { section: 'analysis', page: <StopStatsPage key={id} stopId={id} /> }
  if (hash.startsWith('#/favorites')) return { section: 'favorites', page: <FavoritesPage /> }
  if (hash.startsWith('#/account')) return { section: 'account', page: <AccountPage /> }
  if (hash.startsWith('#/map')) return { section: 'map', page: <MapPage />, fullBleed: true }
  return { section: 'home', page: <HomePage /> }
}

// Light / dark (grey) theme, remembered in this browser.
function useDarkMode() {
  const [dark, setDark] = useState(() => {
    try {
      return localStorage.getItem('theme') === 'dark'
    } catch {
      return false
    }
  })
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    try {
      localStorage.setItem('theme', dark ? 'dark' : 'light')
    } catch {
      // private mode / blocked storage: the choice just is not remembered
    }
  }, [dark])
  return useMemo(() => ({ dark, toggle: () => setDark((value) => !value) }), [dark])
}

// Content column: 1200 px at most, about the golden ratio (61.8%) of a 1920 px screen.
const COLUMN = 'mx-auto w-full max-w-[1200px] px-4 sm:px-6'

function App() {
  const theme = useDarkMode()
  const hash = useHash()
  const { section, page, fullBleed } = route(hash)
  const main = useRef<HTMLElement>(null)
  useKeptScroll(main, hash)

  return (
    <ThemeContext.Provider value={theme}>
      <AccountProvider>
        <FavoritesProvider>
          <div className="flex h-dvh flex-col bg-page">
            <header className="z-[1100] shrink-0 border-b bg-background">
              <div className={cn(COLUMN, 'flex h-14 items-center gap-4')}>
                <a href="#/" className="flex items-center gap-2 font-semibold">
                  <BusFront className="size-5" />
                  Întârzieri STB
                </a>
                <nav className="ml-auto hidden gap-1 md:flex">
                  {NAV.map((item) => (
                    <a
                      key={item.section}
                      href={item.href}
                      className={cn(
                        'flex items-center gap-2 rounded-md px-3 py-1.5 text-sm transition-colors',
                        item.section === section ? 'bg-muted font-medium' : 'text-muted-foreground hover:text-foreground',
                      )}
                    >
                      <item.icon className="size-4" />
                      {item.label}
                    </a>
                  ))}
                </nav>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={theme.toggle}
                  aria-label={theme.dark ? 'Temă luminoasă' : 'Temă întunecată'}
                  className="ml-auto md:ml-0"
                >
                  {theme.dark ? <Sun /> : <Moon />}
                </Button>
              </div>
            </header>

            <main ref={main} className={cn('relative min-h-0 flex-1', fullBleed ? 'overflow-hidden' : 'overflow-y-auto')}>
              {fullBleed ? page : <div className={cn(COLUMN, 'py-5 pb-10')}>{page}</div>}
            </main>

            {/* phones: tab bar at the bottom, within thumb reach */}
            <nav className="z-[1100] grid shrink-0 grid-cols-5 border-t bg-background pb-[env(safe-area-inset-bottom)] md:hidden">
              {NAV.map((item) => (
                <a
                  key={item.section}
                  href={item.href}
                  className={cn(
                    'flex flex-col items-center gap-0.5 py-2 text-xs',
                    item.section === section ? 'font-medium text-foreground' : 'text-muted-foreground',
                  )}
                >
                  <item.icon className="size-5" />
                  {item.label}
                </a>
              ))}
            </nav>
          </div>
        </FavoritesProvider>
      </AccountProvider>
    </ThemeContext.Provider>
  )
}

export default App
