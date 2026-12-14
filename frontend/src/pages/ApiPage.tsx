import { useState, type ReactNode } from 'react'
import { Check, ChevronRight, Copy, ExternalLink } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { BackLink } from '@/components/common'
import { cn } from '@/lib/utils'

// The examples use the address of the site they are read on.
const ORIGIN = window.location.origin
const EXAMPLE = `${ORIGIN}/api/lines/57/stats?date_from=2026-12-07&date_to=2026-12-13`

const SNIPPETS = [
  { label: 'curl', code: `curl "${EXAMPLE}"` },
  {
    label: 'Python',
    code: `import requests

response = requests.get(
    "${ORIGIN}/api/lines/57/stats",
    params={"date_from": "2026-12-07", "date_to": "2026-12-13"},
)
response.raise_for_status()
for direction in response.json()["directions"]:
    print(direction["headsign"], direction["on_time_pct"])`,
  },
]

// The real answer for those days, which are over: it stays the same.
const ANSWER = `{
  "route_id": "57",
  "short_name": "41",
  "vehicle_type": "tram",
  "color": "BE1622",
  "date_from": "2026-12-07",
  "date_to": "2026-12-13",
  "directions": [
    {
      "direction_id": 0,
      "headsign": "Ghencea",
      "observation_count": 24496,
      "mean_delay_seconds": 64.26081809274984,
      "median_delay_seconds": 55.0,
      "p90_delay_seconds": 220.0,
      "on_time_pct": 72.24853037230568
    },
    {
      "direction_id": 1,
      "headsign": "Piata Presei",
      "observation_count": 24315,
      "mean_delay_seconds": 110.00024676125848,
      "median_delay_seconds": 101.0,
      "p90_delay_seconds": 282.0,
      "on_time_pct": 65.80300226197821
    }
  ],
  "message": null
}`

// `docs`: the place in /api/docs, "<tag>/<operation id>" of the endpoint.
const ENDPOINTS = [
  {
    path: '/api/search',
    text: 'Caută o linie după număr sau o stație după nume și îi află codul',
    docs: 'search/search_api_search_get',
  },
  {
    path: '/api/lines/{route_id}/stats',
    text: 'Întârzierile unei linii, pe fiecare sens; separat, pe ore, pe zile și distribuția lor',
    docs: 'lines/line_stats_api_lines__route_id__stats_get',
  },
  {
    path: '/api/stations/{station_id}/stats',
    text: 'Întârzierile dintr-o stație, pentru fiecare linie, și pe intervale orare',
    docs: 'stations/station_stats_api_stations__station_id__stats_get',
  },
  {
    path: '/api/rankings',
    text: 'Liniile și stațiile cu cele mai mari întârzieri medii',
    docs: 'rankings/rankings_api_rankings_get',
  },
  {
    path: '/api/arrivals',
    text: 'Fiecare sosire înregistrată: ora programată, ora reală și întârzierea',
    docs: 'arrivals/list_arrivals_api_arrivals_get',
  },
  {
    path: '/api/export/arrivals.csv',
    text: 'Aceleași sosiri, într-un singur fișier CSV',
    docs: 'export/export_arrivals_api_export_arrivals_csv_get',
  },
  {
    path: '/api/coverage',
    text: 'Când au fost colectate datele și ce goluri există',
    docs: 'coverage/coverage_api_coverage_get',
  },
]

function Code({ children, label, className }: { children: string; label: string; className?: string }) {
  return (
    // focusable, so that a long line can be scrolled from the keyboard
    <pre
      tabIndex={0}
      aria-label={label}
      className={cn('overflow-auto rounded-lg bg-muted/60 dark:scheme-dark p-3 font-mono text-xs leading-relaxed', className)}
    >
      <code>{children}</code>
    </pre>
  )
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  // Browsers only offer the clipboard over HTTPS and on localhost.
  if (!navigator.clipboard) return null
  function copy() {
    navigator.clipboard.writeText(text).then(
      () => {
        setCopied(true)
        setTimeout(() => setCopied(false), 2000)
      },
      () => {}, // refused by the browser: the text can still be selected
    )
  }
  return (
    <Button variant="ghost" size="sm" onClick={copy}>
      {copied ? <Check /> : <Copy />}
      <span aria-live="polite">{copied ? 'Copiat' : 'Copiază'}</span>
    </Button>
  )
}

function Example() {
  const [chosen, setChosen] = useState(0)
  const { label, code } = SNIPPETS[chosen]
  return (
    <Card>
      <CardHeader>
        <CardTitle>Exemplu</CardTitle>
        <CardDescription>Cât de punctual a fost tramvaiul 41 între 7 și 13 decembrie 2026</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-3">
            <div className="flex rounded-lg bg-muted p-1">
              {SNIPPETS.map((snippet, i) => (
                <button
                  key={snippet.label}
                  type="button"
                  aria-pressed={i === chosen}
                  onClick={() => setChosen(i)}
                  className={cn(
                    'rounded-md px-3 py-1 text-sm transition-colors',
                    i === chosen ? 'bg-background font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground',
                  )}
                >
                  {snippet.label}
                </button>
              ))}
            </div>
            <CopyButton key={label} text={code} />
          </div>
          <Code label={`Cererea în ${label}`}>{code}</Code>
          <p className="text-sm text-muted-foreground">
            Codul unei linii nu este numărul ei: 41 are codul 57, aflat cu{' '}
            <a href="/api/search?q=41" target="_blank" rel="noreferrer" className="text-foreground underline">
              /api/search?q=41
            </a>
            .
          </p>
        </div>
        <div className="space-y-2">
          <h3 className="text-sm font-medium">Răspunsul</h3>
          <Code label="Răspunsul" className="max-h-80">
            {ANSWER}
          </Code>
        </div>
      </CardContent>
    </Card>
  )
}

// Two of these stand side by side with the same number of rules. On wide screens
// the rows are shared (subgrid), so the lines of one continue in the other.
function Rules({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="gap-0 md:row-span-4 md:grid md:grid-rows-subgrid">
      <CardHeader className="pb-2">
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <dl className="mx-(--card-spacing) divide-y text-sm md:row-span-3 md:grid md:grid-rows-subgrid">{children}</dl>
    </Card>
  )
}

function Rule({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="space-y-0.5 py-2.5 last:pb-0">
      <dt className="font-medium">{name}</dt>
      <dd className="text-muted-foreground">{children}</dd>
    </div>
  )
}

// Introduction to the public API (US-16). The complete reference is /api/docs,
// generated from the code; only what does not change often is repeated here.
function ApiPage() {
  return (
    <div className="space-y-4">
      <BackLink href="#/analysis" />
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">API public</h1>
          <p className="text-sm text-muted-foreground">
            Întârzierile de pe acest site, pentru programul tău: gratuit, doar citire, fără cont.
          </p>
        </div>
        <Button asChild className="h-10">
          <a href="/api/docs" target="_blank" rel="noreferrer">
            Documentația completă
            <ExternalLink />
          </a>
        </Button>
      </div>

      <Example />

      <section className="space-y-2">
        <h2 className="px-1 text-sm font-medium text-muted-foreground">Ce poți citi</h2>
        <Card className="gap-0 divide-y py-0">
          {ENDPOINTS.map(({ path, text, docs }) => (
            <a
              key={path}
              href={`/api/docs#/${docs}`}
              target="_blank"
              rel="noreferrer"
              className="flex min-h-14 items-center gap-3 px-4 py-3 hover:bg-muted/60 active:bg-muted"
            >
              <div className="min-w-0">
                <div className="font-mono text-sm font-medium break-words">{path}</div>
                <div className="text-sm text-muted-foreground">{text}</div>
              </div>
              <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground" />
            </a>
          ))}
        </Card>
      </section>

      <div className="grid gap-4 md:grid-cols-2 md:grid-rows-[repeat(4,auto)] md:gap-y-0">
        <Rules title="Cum ceri datele">
          <Rule name="Câte cereri">
            Cel mult 120 pe minut de la o adresă IP. Peste limită primești <code>429</code>, iar{' '}
            <code>Retry-After</code> spune câte secunde să aștepți.
          </Rule>
          <Rule name="Ce perioadă">
            Ultimele 7 zile, dacă nu alegi alta cu <code>date_from</code> și <code>date_to</code>. Zilele noi apar în
            noaptea următoare.
          </Rule>
          <Rule name="Multe sosiri">
            <code>/api/arrivals</code> răspunde în pagini: repetă cererea cu <code>cursor</code> egal cu{' '}
            <code>next_cursor</code>, până devine <code>null</code>.
          </Rule>
        </Rules>
        <Rules title="Cum citești răspunsul">
          <Rule name="Întârzieri">
            În secunde. O valoare negativă înseamnă că vehiculul a venit mai devreme decât în orar.
          </Rule>
          <Rule name="La timp">
            De la cel mult 1 minut mai devreme până la cel mult 3 minute mai târziu. <code>on_time_pct</code> este
            procentul acestor sosiri.
          </Rule>
          <Rule name="Ore">
            Ora României, în format ISO 8601, cu fusul orar: <code className="whitespace-nowrap">2026-12-11T05:11:51+02:00</code>.
          </Rule>
        </Rules>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>De unde vin datele</CardTitle>
        </CardHeader>
        {/* the same two columns as the cards above */}
        <CardContent className="grid gap-x-[calc(1rem+2*var(--card-spacing))] gap-y-3 text-sm text-muted-foreground md:grid-cols-2">
          <p>
            Orarul și pozițiile vehiculelor sunt date deschise, publicate de TPBI (Asociația de Dezvoltare
            Intercomunitară pentru Transport Public București-Ilfov). Întârzierile sunt calculate de acest site.
          </p>
          <p>
            Datele TPBI sunt gratuite și doar cu titlu informativ. Nu pot fi vândute, iar folosirea lor într-un context
            legal cere acordul scris al TPBI. Vezi{' '}
            <a
              href="https://mo-bi.ro/node/17"
              target="_blank"
              rel="noreferrer"
              className="text-foreground underline"
            >
              termenii datelor deschise
            </a>
            .
          </p>
        </CardContent>
      </Card>
    </div>
  )
}

export default ApiPage
