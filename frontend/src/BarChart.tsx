import { minutes } from './format.ts'

export type Bar = {
  // Full name, shown in the tooltip and the table (e.g. "07:00-08:00").
  label: string
  // Text under the bar; '' leaves it out so dense axes do not collide.
  tick: string
  // Plotted value (by default a mean delay in seconds); null = no observation.
  value: number | null
  count: number
  highlighted: boolean
}

const WIDTH = 720
const HEIGHT = 220
const PAD = { top: 16, right: 8, bottom: 24, left: 64 }
const GAP = 2 // surface gap between adjacent bars
// Emphasis: one highlighted bar, the others neutral (named in text as well).
const BAR = '#8c959f'
const HIGHLIGHT = '#0969da'
const INK = '#59636e'

type Props = {
  title: string
  bars: Bar[]
  // How a value is written (axis, tooltip, table); default: "+1,5 min".
  format?: (value: number) => string
  // Header of the value column in the table.
  valueLabel?: string
}

// One value per bucket, from a zero line: negative values (early arrivals) go below it.
function BarChart({ title, bars, format = minutes, valueLabel = 'Întârziere medie' }: Props) {
  const values = bars.flatMap((bar) => (bar.value === null ? [] : [bar.value]))
  const top = Math.max(0, ...values)
  const bottom = Math.min(0, ...values)
  const span = top - bottom || 1
  const plotWidth = WIDTH - PAD.left - PAD.right
  const plotHeight = HEIGHT - PAD.top - PAD.bottom
  const y = (value: number) => PAD.top + ((top - value) / span) * plotHeight
  const band = plotWidth / bars.length
  const describe = (bar: Bar) =>
    bar.value === null ? `${bar.label}: fără date` : `${bar.label}: ${format(bar.value)} (${bar.count} observații)`

  return (
    <figure>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} width="100%" role="img" aria-label={title}>
        {/* value axis: the extremes and zero */}
        {[top, 0, bottom]
          .filter((value, i) => i === 1 || Math.abs(y(value) - y(0)) >= 14) // no label on top of zero's
          .map((value) => (
          <text key={value} x={PAD.left - 6} y={y(value)} textAnchor="end" dominantBaseline="middle" fontSize={11} fill={INK}>
            {format(value)}
          </text>
        ))}
        {bars.map((bar, i) => {
          const x = PAD.left + i * band
          const height = bar.value === null ? 0 : Math.abs(y(bar.value) - y(0))
          return (
            <g key={bar.label}>
              {/* hover target: the whole band, larger than the bar */}
              <rect x={x} y={PAD.top} width={band} height={plotHeight} fill="transparent">
                <title>{describe(bar)}</title>
              </rect>
              {bar.value !== null && (
                <rect
                  x={x + GAP / 2}
                  y={bar.value >= 0 ? y(bar.value) : y(0)}
                  width={band - GAP}
                  height={height}
                  fill={bar.highlighted ? HIGHLIGHT : BAR}
                  pointerEvents="none"
                />
              )}
              {bar.tick && (
                <text x={x + band / 2} y={HEIGHT - 8} textAnchor="middle" fontSize={11} fill={INK}>
                  {bar.tick}
                </text>
              )}
            </g>
          )
        })}
        <line x1={PAD.left} x2={WIDTH - PAD.right} y1={y(0)} y2={y(0)} stroke={INK} />
      </svg>
      <figcaption>{title}</figcaption>
      {/* the same numbers as a table, for screen readers and exact values */}
      <details>
        <summary>Tabel</summary>
        <table>
          <thead>
            <tr>
              <th>Interval</th>
              <th>{valueLabel}</th>
              <th>Observații</th>
            </tr>
          </thead>
          <tbody>
            {bars.map((bar) => (
              <tr key={bar.label}>
                <td>{bar.highlighted ? <strong>{bar.label}</strong> : bar.label}</td>
                <td>{bar.value === null ? '—' : format(bar.value)}</td>
                <td>{bar.count.toLocaleString('ro-RO')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  )
}

export default BarChart
