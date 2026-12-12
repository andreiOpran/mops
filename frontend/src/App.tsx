import { useEffect, useState } from 'react'
import LineStatsPage from './LineStatsPage.tsx'
import Search from './Search.tsx'
import StopStatsPage from './StopStatsPage.tsx'

// Minimal hash routing: #/ = search, #/lines/<route_id> = line statistics,
// #/stops/<stop_id> = stop statistics.
function useHash(): string {
  const [hash, setHash] = useState(window.location.hash)
  useEffect(() => {
    const onChange = () => setHash(window.location.hash)
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return hash
}

function App() {
  const hash = useHash()
  const line = /^#\/lines\/([^/]+)$/.exec(hash)
  const stop = /^#\/stops\/([^/]+)$/.exec(hash)

  return (
    <main>
      <h1>
        <a href="#/">Monitorizare întârzieri STB</a>
      </h1>
      {line ? (
        <LineStatsPage key={line[1]} routeId={decodeURIComponent(line[1])} />
      ) : stop ? (
        <StopStatsPage key={stop[1]} stopId={decodeURIComponent(stop[1])} />
      ) : (
        <Search />
      )}
    </main>
  )
}

export default App
