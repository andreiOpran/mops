import { useEffect, useState, type ReactNode } from 'react'
import { ChevronRight, MapPin, Search as SearchIcon } from 'lucide-react'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { ErrorMessage, Notice } from '@/components/common'
import { useKept } from '@/navigation'
import { search, VEHICLE_LABELS, type SearchResponse } from './api.ts'
import LineBadge from './LineBadge.tsx'

function ResultList({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="px-1 text-sm font-medium text-muted-foreground">{title}</h2>
      <Card className="gap-0 py-0">
        <ul className="divide-y">{children}</ul>
      </Card>
    </section>
  )
}

function ResultLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <li>
      <a href={href} className="flex min-h-14 items-center gap-3 px-4 py-3 hover:bg-muted/60 active:bg-muted">
        {children}
        <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground" />
      </a>
    </li>
  )
}

function Search({ base = '' }: { base?: string }) {
  const [query, setQuery] = useKept('search', '')
  const [result, setResult] = useState<SearchResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const q = query.trim()
    if (!q) {
      return
    }
    const controller = new AbortController()
    const timer = setTimeout(() => {
      search(q, controller.signal)
        .then((data) => {
          setResult(data)
          setError(null)
        })
        .catch((err: Error) => {
          if (err.name !== 'AbortError') setError(err.message)
        })
    }, 250)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [query])

  const shown = query.trim() ? result : null

  return (
    <div className="space-y-5">
      <div className="relative">
        <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-5 -translate-y-1/2 text-muted-foreground" />
        <Input
          aria-label="Caută"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Linie sau stație"
          className="h-12 bg-background pl-10 text-base"
          autoFocus
        />
      </div>

      {error && <ErrorMessage>{error}</ErrorMessage>}

      {shown && shown.lines.length === 0 && shown.stops.length === 0 && <Notice>Niciun rezultat.</Notice>}

      {shown && shown.lines.length > 0 && (
        <ResultList title="Linii">
          {shown.lines.map((line) => (
            <ResultLink key={line.route_id} href={`#${base}/lines/${encodeURIComponent(line.route_id)}`}>
              <LineBadge number={line.short_name} color={line.color} />
              <div className="min-w-0">
                <div className="font-medium">{VEHICLE_LABELS[line.vehicle_type]}</div>
                {line.termini.length > 0 && (
                  <div className="truncate text-sm text-muted-foreground">{line.termini.join(' – ')}</div>
                )}
              </div>
            </ResultLink>
          ))}
        </ResultList>
      )}

      {shown && shown.stops.length > 0 && (
        <ResultList title="Stații">
          {shown.stops.map((stop) => (
            <ResultLink key={stop.stop_id} href={`#${base}/stops/${encodeURIComponent(stop.stop_id)}`}>
              <MapPin className="size-5 shrink-0 text-muted-foreground" />
              <div className="min-w-0">
                <div className="font-medium">{stop.name}</div>
                {stop.description && <div className="truncate text-sm text-muted-foreground">{stop.description}</div>}
              </div>
            </ResultLink>
          ))}
        </ResultList>
      )}
    </div>
  )
}

export default Search
