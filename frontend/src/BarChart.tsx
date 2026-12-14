import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import type { Bar } from '@/components/BarPlot'
import Bars from '@/components/Bars'
import { minutes } from './format.ts'

const HEIGHT = 200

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
  return (
    <figure className="space-y-2">
      <figcaption className="text-sm text-muted-foreground">{title}</figcaption>
      <Bars title={title} bars={bars} format={format} height={HEIGHT} />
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
