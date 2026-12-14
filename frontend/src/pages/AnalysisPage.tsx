import type { ReactNode } from 'react'
import { CalendarCheck, ChevronRight, CodeXml, ListOrdered, type LucideIcon } from 'lucide-react'
import { Card } from '@/components/ui/card'
import Search from '@/Search'

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="px-1 text-sm font-medium text-muted-foreground">{title}</h2>
      <Card className="gap-0 divide-y py-0">{children}</Card>
    </section>
  )
}

function PageLink({ href, icon: Icon, name, text }: { href: string; icon: LucideIcon; name: string; text: string }) {
  return (
    <a href={href} className="flex min-h-14 items-center gap-3 px-4 py-3 hover:bg-muted/60 active:bg-muted">
      <Icon className="size-5 shrink-0 text-muted-foreground" />
      <div className="min-w-0">
        <div className="font-medium">{name}</div>
        <div className="text-sm text-muted-foreground">{text}</div>
      </div>
      <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground" />
    </a>
  )
}

// Start of the detailed statistics. The pages are grouped by the users they were
// made for (section 2 of docs/01-requirements.md); all of them are open to anyone.
function AnalysisPage() {
  return (
    <div className="space-y-5">
      <div className="space-y-4">
        <h1 className="text-xl font-semibold">Analiză detaliată</h1>
        <Search base="/analysis" />
      </div>
      <Group title="Pentru planificare">
        <PageLink
          href="#/analysis/rankings"
          icon={ListOrdered}
          name="Clasamente"
          text="Liniile și stațiile cu cele mai mari întârzieri"
        />
      </Group>
      <Group title="Pentru cercetare și programatori">
        <PageLink
          href="#/analysis/coverage"
          icon={CalendarCheck}
          name="Acoperirea datelor"
          text="Când au fost colectate datele și ce goluri există"
        />
        <PageLink
          href="#/analysis/api"
          icon={CodeXml}
          name="API public"
          text="Datele site-ului, pentru programul tău"
        />
      </Group>
    </div>
  )
}

export default AnalysisPage
