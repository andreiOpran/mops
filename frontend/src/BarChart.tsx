import { useEffect, useRef, useState } from 'react'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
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

const HEIGHT = 200
const PAD = { top: 12, right: 4, bottom: 22, left: 56 }
const GAP = 2 // surface gap between adjacent bars

type Props = {
  title: string
  bars: Bar[]
  // How a value is written (axis, tooltip, table); default: "+1,5 min".
  format?: (value: number) => string
  // Header of the value column in the table.
  valueLabel?: string
}

// Width of the element in CSS pixels, so the chart is drawn at its real size
// (readable labels on a phone instead of a scaled-down desktop drawing).
function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const element = ref.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

// One value per bucket, from a zero line: negative values (early arrivals) go below it.
function BarChart({ title, bars, format = minutes, valueLabel = 'Întârziere medie' }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const values = bars.flatMap((bar) => (bar.value === null ? [] : [bar.value]))
  const top = Math.max(0, ...values)
  const bottom = Math.min(0, ...values)
  const span = top - bottom || 1
  const plotWidth = Math.max(width - PAD.left - PAD.right, 1)
  const plotHeight = HEIGHT - PAD.top - PAD.bottom
  const y = (value: number) => PAD.top + ((top - value) / span) * plotHeight
  const band = plotWidth / bars.length
  const describe = (bar: Bar) =>
    bar.value === null ? `${bar.label}: fără date` : `${bar.label}: ${format(bar.value)} (${bar.count} observații)`

  return (
    <figure className="space-y-2">
      <figcaption className="text-sm text-muted-foreground">{title}</figcaption>
      <div ref={ref}>
        {width > 0 && (
          <svg width={width} height={HEIGHT} role="img" aria-label={title} className="block">
            {/* value axis: the extremes and zero */}
            {[top, 0, bottom]
              .filter((value, i) => i === 1 || Math.abs(y(value) - y(0)) >= 14) // no label on top of zero's
              .map((value) => (
                <text
                  key={value}
                  x={PAD.left - 6}
                  y={y(value)}
                  textAnchor="end"
                  dominantBaseline="middle"
                  className="fill-muted-foreground text-[11px]"
                >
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
                      width={Math.max(band - GAP, 1)}
                      height={height}
                      rx={Math.min(2, band / 4)}
                      className={bar.highlighted ? 'fill-foreground/75' : 'fill-muted-foreground/30'}
                      pointerEvents="none"
                    />
                  )}
                  {bar.tick && (
                    <text
                      x={x + band / 2}
                      y={HEIGHT - 6}
                      textAnchor="middle"
                      className="fill-muted-foreground text-[11px]"
                    >
                      {bar.tick}
                    </text>
                  )}
                </g>
              )
            })}
            <line x1={PAD.left} x2={width - PAD.right} y1={y(0)} y2={y(0)} className="stroke-muted-foreground/50" />
          </svg>
        )}
      </div>
      {/* the same numbers as a table, for screen readers and exact values */}
      <details className="text-sm">
        <summary className="cursor-pointer text-muted-foreground">Tabel</summary>
        <Table className="mt-2">
          <TableHeader>
            <TableRow>
              <TableHead>Interval</TableHead>
              <TableHead className="text-right">{valueLabel}</TableHead>
              <TableHead className="text-right">Observații</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {bars.map((bar) => (
              <TableRow key={bar.label} className={bar.highlighted ? 'font-medium' : undefined}>
                <TableCell>{bar.label}</TableCell>
                <TableCell className="text-right tabular-nums">{bar.value === null ? '—' : format(bar.value)}</TableCell>
                <TableCell className="text-right tabular-nums">{bar.count.toLocaleString('ro-RO')}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </details>
    </figure>
  )
}

export default BarChart
