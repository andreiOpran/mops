import { cn } from '@/lib/utils'

// Line number on its route colour from the timetable (e.g. red for trams).
function LineBadge({ number, color, large = false }: { number: string; color: string | null; large?: boolean }) {
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded-md bg-neutral-500 font-bold text-white tabular-nums',
        large ? 'h-10 min-w-12 px-2.5 text-lg' : 'h-7 min-w-10 px-2 text-sm',
      )}
      style={color ? { backgroundColor: `#${color}` } : undefined}
    >
      {number}
    </span>
  )
}

export default LineBadge
