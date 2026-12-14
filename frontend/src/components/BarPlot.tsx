import { Bar as BarSeries, BarChart, ReferenceLine, XAxis, YAxis } from 'recharts'
import { ChartContainer, ChartTooltip, ChartTooltipContent } from '@/components/ui/chart'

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

const NORMAL = 'color-mix(in oklab, var(--muted-foreground) 30%, transparent)'
const HIGHLIGHTED = 'color-mix(in oklab, var(--foreground) 75%, transparent)'

export type BarPlotProps = {
  title: string
  bars: Bar[]
  // How a value is written (axis and tooltip).
  format: (value: number) => string
  height: number
  // Only the bars, without axes, all drawn upwards: values under zero get the
  // shortest bar and keep their real value in the tooltip.
  bare?: boolean
  highlightColor?: string
}

// The drawing of a bar chart. Pointing at a bar, tapping it, or the arrow keys
// show its exact value. Loaded on its own (Bars.tsx): the chart library is
// larger than the rest of the page.
function BarPlot({ title, bars, format, height, bare = false, highlightColor = HIGHLIGHTED }: BarPlotProps) {
  const data = bars.map((bar) => ({
    ...bar,
    height: bar.value !== null && bare ? Math.max(0, bar.value) : bar.value,
    fill: bar.highlighted ? highlightColor : NORMAL,
  }))
  const values = data.flatMap((bar) => (bar.height === null ? [] : [bar.height]))
  const top = Math.max(0, ...values)
  const bottom = Math.min(0, ...values)
  const span = top - bottom || 1
  // value axis: the extremes and zero, without one on top of zero's label
  const ticks = [bottom, 0, top].filter((value, i) => i === 1 || Math.abs(value) / span >= 0.09)

  return (
    <ChartContainer
      config={{}}
      // no frame around the bars after a tap: the tooltip already marks the bar
      className="aspect-auto w-full [&_[class*=recharts-zIndex-layer]]:outline-none"
      style={{ height }}
      aria-label={title}
    >
      <BarChart
        data={data}
        margin={bare ? { top: 0, right: 0, bottom: 0, left: 0 } : { top: 12, right: 4, bottom: 0, left: 0 }}
        barCategoryGap={bare ? '10%' : 1}
      >
        <XAxis
          dataKey="label"
          hide={bare}
          interval={0}
          height={22}
          axisLine={false}
          tickLine={false}
          tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
          tickFormatter={(_, i) => bars[i]?.tick ?? ''}
        />
        <YAxis
          hide={bare}
          width={62}
          domain={[bottom, top || 1]}
          ticks={ticks}
          interval={0}
          axisLine={false}
          tickLine={false}
          tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
          // a plain space would break "+2,4 min" into two lines
          tickFormatter={(value) => format(value).replace(' ', '\u00a0')}
        />
        <ChartTooltip
          filterNull={false}
          isAnimationActive={false}
          content={
            <ChartTooltipContent
              hideLabel
              className="border-border bg-popover"
              formatter={(_value, _name, _item, _index, payload) => {
                const bar = payload as unknown as Bar
                return (
                  <div className="space-y-0.5">
                    <div className="text-muted-foreground">{bar.label}</div>
                    <div className="text-sm font-semibold text-foreground tabular-nums">
                      {bar.value === null ? 'fără date' : format(bar.value)}
                    </div>
                    {bar.value !== null && (
                      <div className="text-muted-foreground tabular-nums">
                        {bar.count.toLocaleString('ro-RO')} observații
                      </div>
                    )}
                  </div>
                )
              }}
            />
          }
        />
        <BarSeries dataKey="height" radius={2} minPointSize={bare ? 5 : 0} isAnimationActive={false} />
        {!bare && <ReferenceLine y={0} className="[&_line]:stroke-muted-foreground/50" />}
      </BarChart>
    </ChartContainer>
  )
}

export default BarPlot
