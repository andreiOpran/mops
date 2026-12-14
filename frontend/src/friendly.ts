// Statistics turned into plain words for travellers (no percentiles, no tables).
// Thresholds: decision 17 in docs/model-date.md.

// Fewer arrivals than this: too little data for a verdict (e.g. a night line at one stop).
export const MIN_OBSERVATIONS = 30

// A median closer to the timetable than this reads "la timp" (seconds).
const ON_TIME_MEDIAN = 30

export type Verdict = { label: string; tone: 'good' | 'fair' | 'poor' }

// Share of arrivals on time (-1 min .. +3 min) -> a verdict a traveller understands.
// Judged on the whole percentage the page shows: 79.6% reads "80%", so it is "on time".
// Not on time is not always late: the median says which, as in `typicalDelay`,
// so the two never contradict each other.
export function verdict(onTimePct: number, medianSeconds: number): Verdict {
  onTimePct = Math.round(onTimePct)
  if (onTimePct >= 80) return { label: 'De obicei la timp', tone: 'good' }
  const early = medianSeconds <= -ON_TIME_MEDIAN
  if (onTimePct >= 60) return { label: early ? 'Uneori mai devreme' : 'Uneori întârzie', tone: 'fair' }
  if (early) return { label: 'Des mai devreme', tone: 'poor' }
  // early about as often as late
  if (medianSeconds < ON_TIME_MEDIAN) return { label: 'Imprevizibil', tone: 'poor' }
  return { label: 'Des întârziat', tone: 'poor' }
}

function wholeMinutes(seconds: number): number {
  return Math.max(1, Math.round(Math.abs(seconds) / 60))
}

// The median delay: "~2 min întârziere", "la timp", "~1 min mai devreme".
export function typicalDelay(medianSeconds: number): string {
  if (Math.abs(medianSeconds) < ON_TIME_MEDIAN) return 'la timp'
  const n = wholeMinutes(medianSeconds)
  return medianSeconds > 0 ? `~${n} min întârziere` : `~${n} min mai devreme`
}

// The 90th percentile: what 9 arrivals out of 10 stay within.
export function worstCaseDelay(p90Seconds: number): string {
  if (p90Seconds < 30) return 'la timp'
  return `cel mult ${wholeMinutes(p90Seconds)} min întârziere`
}

// Hours to call out as the worst: the two highest means among hours with a
// meaningful number of observations (at least 5% of the busiest hour).
export function worstHours(hours: { hour: number; observation_count: number; mean_delay_seconds: number | null }[]) {
  const busiest = Math.max(0, ...hours.map((h) => h.observation_count))
  return hours
    .filter((h) => h.mean_delay_seconds !== null && h.observation_count >= busiest * 0.05)
    .sort((a, b) => (b.mean_delay_seconds ?? 0) - (a.mean_delay_seconds ?? 0))
    .slice(0, 2)
    .map((h) => h.hour)
    .sort((a, b) => a - b)
}

export function hourRange(hour: number): string {
  const hh = (h: number) => String(h % 24).padStart(2, '0')
  return `${hh(hour)}:00–${hh(hour + 1)}:00`
}
