// Formatting and checks shared by the statistics pages.

export const MAX_RANGE_DAYS = 366
// Statistics of the whole network, not of one line or station.
export const MAX_NETWORK_DAYS = 31

// "+1,5 min" / "-0,8 min"
export function minutes(seconds: number): string {
  const value = (seconds / 60).toLocaleString('ro-RO', { maximumFractionDigits: 1, minimumFractionDigits: 1 })
  return `${seconds > 0 ? '+' : ''}${value} min`
}

export function percent(value: number): string {
  return `${value.toLocaleString('ro-RO', { maximumFractionDigits: 1 })}%`
}

// Number of days from `from` to `to`, both included (ISO dates).
export function days(from: string, to: string): number {
  return (Date.parse(to) - Date.parse(from)) / 86_400_000 + 1
}

// Error for a date range the API would reject, or null.
export function rangeError(dateFrom: string, dateTo: string, maxDays = MAX_RANGE_DAYS): string | null {
  // ISO dates compare correctly as strings.
  if (dateFrom > dateTo) return 'Data de început trebuie să fie înaintea datei de sfârșit.'
  if (days(dateFrom, dateTo) > maxDays) return `Intervalul poate avea cel mult ${maxDays} de zile.`
  return null
}
