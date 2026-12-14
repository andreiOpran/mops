import { lazy, Suspense } from 'react'
import { Skeleton } from '@/components/ui/skeleton'
import type { BarPlotProps } from '@/components/BarPlot'

const BarPlot = lazy(() => import('@/components/BarPlot'))

// BarPlot, with its place kept while the chart library loads.
function Bars(props: BarPlotProps) {
  return (
    <Suspense fallback={<Skeleton className="w-full" style={{ height: props.height }} />}>
      <BarPlot {...props} />
    </Suspense>
  )
}

export default Bars
