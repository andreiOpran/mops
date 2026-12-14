import type { MouseEvent, ReactNode } from 'react'
import { AlertCircle, ArrowLeft } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { goBack } from '@/navigation'

// To the page the visitor came from. `href` is for when there is none (the page
// was opened directly) and for opening it in a new tab.
export function BackLink({ href = '#/' }: { href?: string }) {
  function onClick(event: MouseEvent) {
    const newTab = event.ctrlKey || event.metaKey || event.shiftKey
    if (!newTab && goBack()) event.preventDefault()
  }
  return (
    <Button variant="ghost" size="sm" asChild className="-ml-2">
      <a href={href} onClick={onClick}>
        <ArrowLeft />
        Înapoi
      </a>
    </Button>
  )
}

export function ErrorMessage({ children }: { children: ReactNode }) {
  return (
    <Alert variant="destructive">
      <AlertCircle />
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <Alert>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  )
}

export function LoadingCard() {
  return (
    <Card>
      <CardHeader>
        <Skeleton className="h-5 w-1/3" />
      </CardHeader>
      <CardContent className="space-y-3">
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-2/3" />
      </CardContent>
    </Card>
  )
}

export function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-muted/60 px-3 py-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-lg font-semibold tabular-nums">{value}</div>
    </div>
  )
}
