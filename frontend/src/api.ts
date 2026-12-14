// Types and calls for the backend API (see http://localhost:8000/api/docs).

export type VehicleType = 'tram' | 'bus' | 'trolleybus' | 'other'

export type LineResult = {
  route_id: string
  short_name: string
  route_type: number
  vehicle_type: VehicleType
  color: string | null
  termini: string[]
}

export type StopResult = {
  stop_id: string
  name: string
  description: string | null
  lat: number
  lon: number
}

// A station: the platforms of one place together (one search result, one map pin).
export type StationPoint = {
  station_id: string
  name: string
  description: string | null
  lat: number
  lon: number
  platform_count: number
}

export type SearchResponse = {
  query: string
  lines: LineResult[]
  // every matching platform (Analiză) ...
  stops: StopResult[]
  // ... and their stations, each once (travellers)
  stations: StationPoint[]
}

export const VEHICLE_LABELS: Record<VehicleType, string> = {
  tram: 'Tramvai',
  bus: 'Autobuz',
  trolleybus: 'Troleibuz',
  other: 'Altul',
}

export async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (response.status === 429) throw new Error('Prea multe cereri. Așteptați un minut și încercați din nou.')
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }
  return (await response.json()) as T
}

export function search(q: string, signal?: AbortSignal): Promise<SearchResponse> {
  return getJson<SearchResponse>(`/api/search?q=${encodeURIComponent(q)}`, signal)
}

export type DirectionStats = {
  direction_id: number | null
  headsign: string | null
  observation_count: number
  mean_delay_seconds: number
  median_delay_seconds: number
  p90_delay_seconds: number
  on_time_pct: number
}

export type LineStats = {
  route_id: string
  short_name: string
  vehicle_type: VehicleType
  color: string | null
  date_from: string
  date_to: string
  directions: DirectionStats[]
  message: string | null
}

export function lineStats(
  routeId: string,
  range: { dateFrom?: string; dateTo?: string },
  signal?: AbortSignal,
): Promise<LineStats> {
  const params = new URLSearchParams()
  if (range.dateFrom) params.set('date_from', range.dateFrom)
  if (range.dateTo) params.set('date_to', range.dateTo)
  return getJson<LineStats>(`/api/lines/${encodeURIComponent(routeId)}/stats?${params}`, signal)
}

export type DelayStats = {
  observation_count: number
  // null when there is no observation
  mean_delay_seconds: number | null
  median_delay_seconds: number | null
  p90_delay_seconds: number | null
  on_time_pct: number | null
}

export type StopLineStats = DelayStats & {
  route_id: string
  short_name: string
  vehicle_type: VehicleType
  color: string | null
  headsign: string | null
}

export type StopStats = {
  stop_id: string
  name: string
  description: string | null
  date_from: string
  date_to: string
  // "HH:MM:SS", scheduled local time; null = all day
  time_from: string | null
  time_to: string | null
  total: DelayStats
  lines: StopLineStats[]
  message: string | null
}

export type StopStatsQuery = { dateFrom?: string; dateTo?: string; timeFrom?: string; timeTo?: string }

export function stopStats(stopId: string, query: StopStatsQuery, signal?: AbortSignal): Promise<StopStats> {
  const params = new URLSearchParams()
  if (query.dateFrom) params.set('date_from', query.dateFrom)
  if (query.dateTo) params.set('date_to', query.dateTo)
  if (query.timeFrom) params.set('time_from', query.timeFrom)
  if (query.timeTo) params.set('time_to', query.timeTo)
  return getJson<StopStats>(`/api/stops/${encodeURIComponent(stopId)}/stats?${params}`, signal)
}

export type BucketDelay = {
  observation_count: number
  // null when there is no observation
  mean_delay_seconds: number | null
}

export type LinePatterns = {
  route_id: string
  short_name: string
  date_from: string
  date_to: string
  // 24 entries, hour 0 first (scheduled time, Bucharest)
  hours: (BucketDelay & { hour: number })[]
  // 7 entries, Monday (1) first
  weekdays: (BucketDelay & { weekday: number })[]
  peak_hour: number | null
  message: string | null
}

export function linePatterns(
  routeId: string,
  range: { dateFrom?: string; dateTo?: string },
  signal?: AbortSignal,
): Promise<LinePatterns> {
  const params = new URLSearchParams()
  if (range.dateFrom) params.set('date_from', range.dateFrom)
  if (range.dateTo) params.set('date_to', range.dateTo)
  return getJson<LinePatterns>(`/api/lines/${encodeURIComponent(routeId)}/patterns?${params}`, signal)
}

export type DelayBin = {
  // [from, to) in seconds; null = open-ended edge bin
  from_seconds: number | null
  to_seconds: number | null
  count: number
  pct: number
}

export type LineDistribution = {
  route_id: string
  short_name: string
  date_from: string
  date_to: string
  observation_count: number
  // null when there is no observation
  early_pct: number | null
  on_time_pct: number | null
  late_pct: number | null
  bins: DelayBin[]
  message: string | null
}

export function lineDistribution(
  routeId: string,
  range: { dateFrom?: string; dateTo?: string },
  signal?: AbortSignal,
): Promise<LineDistribution> {
  const params = new URLSearchParams()
  if (range.dateFrom) params.set('date_from', range.dateFrom)
  if (range.dateTo) params.set('date_to', range.dateTo)
  return getJson<LineDistribution>(`/api/lines/${encodeURIComponent(routeId)}/distribution?${params}`, signal)
}

// Link to the CSV export of the arrivals (US-10). A plain link: the browser
// streams the file to disk, the page never holds it.
export function exportUrl(filters: { routeId?: string; stopId?: string; dateFrom?: string; dateTo?: string }): string {
  const params = new URLSearchParams()
  if (filters.routeId) params.set('route_id', filters.routeId)
  if (filters.stopId) params.set('stop_id', filters.stopId)
  if (filters.dateFrom) params.set('date_from', filters.dateFrom)
  if (filters.dateTo) params.set('date_to', filters.dateTo)
  return `/api/export/arrivals.csv?${params}`
}

export type PathStop = { stop_id: string; name: string; lat: number; lon: number }

export type LinePath = {
  route_id: string
  short_name: string
  color: string | null
  directions: { direction_id: number | null; headsign: string | null; stops: PathStop[] }[]
}

export function linePath(routeId: string, signal?: AbortSignal): Promise<LinePath> {
  return getJson<LinePath>(`/api/lines/${encodeURIComponent(routeId)}/path`, signal)
}

export function listStations(signal?: AbortSignal): Promise<StationPoint[]> {
  return getJson<StationPoint[]>('/api/stations', signal)
}

export type StationLineStats = DelayStats & {
  route_id: string
  short_name: string
  vehicle_type: VehicleType
  color: string | null
  direction_id: number | null
  headsign: string | null
}

export type StationStats = {
  station_id: string
  name: string
  description: string | null
  lat: number
  lon: number
  date_from: string
  date_to: string
  time_from: string | null
  time_to: string | null
  lines: StationLineStats[]
  platforms: { stop_id: string; name: string; description: string | null }[]
  message: string | null
}

export type LiveStationArrival = {
  route_id: string
  short_name: string
  vehicle_type: VehicleType
  color: string | null
  headsign: string | null
  direction_id: number | null
  stop_id: string
  scheduled_at: string
  estimated_at: string
  delay_seconds: number
  status: 'early' | 'on_time' | 'late'
  source: 'realtime' | 'schedule'
}

export type LiveStationArrivals = {
  station_id: string
  name: string
  mode: 'realtime' | 'schedule'
  updated_at: string | null
  message: string | null
  arrivals: LiveStationArrival[]
}

export function liveStationArrivals(stationId: string, signal?: AbortSignal): Promise<LiveStationArrivals> {
  return getJson<LiveStationArrivals>(`/api/stations/${encodeURIComponent(stationId)}/arrivals`, signal)
}

export function stationStats(stationId: string, query: StopStatsQuery, signal?: AbortSignal): Promise<StationStats> {
  const params = new URLSearchParams()
  if (query.dateFrom) params.set('date_from', query.dateFrom)
  if (query.dateTo) params.set('date_to', query.dateTo)
  if (query.timeFrom) params.set('time_from', query.timeFrom)
  if (query.timeTo) params.set('time_to', query.timeTo)
  return getJson<StationStats>(`/api/stations/${encodeURIComponent(stationId)}/stats?${params}`, signal)
}

export type LiveVehicleStatus = 'on_time' | 'minor_delay' | 'major_delay' | 'unknown'

export type LiveVehicle = {
  vehicle_id: string
  trip_id: string
  route_id: string
  short_name: string
  vehicle_type: VehicleType
  color: string | null
  headsign: string | null
  latitude: number
  longitude: number
  updated_at: string
  next_stop_id: string | null
  next_stop: string | null
  delay_seconds: number | null
  status: LiveVehicleStatus
}

export type LiveVehicles = { updated_at: string | null; message: string | null; vehicles: LiveVehicle[] }

export function liveVehicles(signal?: AbortSignal): Promise<LiveVehicles> {
  return getJson<LiveVehicles>('/api/vehicles', signal)
}

// When the data was collected (US-09). Times are ISO 8601, Bucharest.
export type CollectionGap = { started_at: string; ended_at: string; duration_seconds: number }

export type Coverage = {
  date_from: string
  date_to: string
  // first and last known poll of the whole collection
  collected_from: string | null
  collected_until: string | null
  // null = unknown: before the collection started or after the last known poll
  days: { day: string; uptime_pct: number | null }[]
  // longer than 5 minutes
  gaps: CollectionGap[]
  message: string | null
}

export function coverage(range: { dateFrom?: string; dateTo?: string }, signal?: AbortSignal): Promise<Coverage> {
  const params = new URLSearchParams()
  if (range.dateFrom) params.set('date_from', range.dateFrom)
  if (range.dateTo) params.set('date_to', range.dateTo)
  return getJson<Coverage>(`/api/coverage?${params}`, signal)
}

// The most delayed lines and stations (US-13), highest mean delay first.
export type RankedDelay = { observation_count: number; mean_delay_seconds: number; on_time_pct: number }

export type Rankings = {
  date_from: string
  date_to: string
  // fewer arrivals than this: not ranked
  min_observations: number
  lines: (RankedDelay & {
    route_id: string
    short_name: string
    vehicle_type: VehicleType
    color: string | null
    termini: string[]
  })[]
  stations: (RankedDelay & { station_id: string; name: string; description: string | null })[]
  // ranked in total, not only the ones returned
  line_count: number
  station_count: number
  message: string | null
}

export function rankings(
  range: { dateFrom?: string; dateTo?: string },
  limit: number,
  signal?: AbortSignal,
): Promise<Rankings> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (range.dateFrom) params.set('date_from', range.dateFrom)
  if (range.dateTo) params.set('date_to', range.dateTo)
  return getJson<Rankings>(`/api/rankings?${params}`, signal)
}
