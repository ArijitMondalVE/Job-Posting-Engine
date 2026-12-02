import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

interface PlaceholderPageProps {
  title: string
  description: string
  phaseNote?: string
}

export function PlaceholderPage({
  title,
  description,
  phaseNote = 'This module is scheduled for implementation in a later phase.',
}: PlaceholderPageProps) {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>{title} Workspace</CardTitle>
          <CardDescription>Phase 1 Foundation Placeholder</CardDescription>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">{phaseNote}</p>
        </CardContent>
      </Card>
    </div>
  )
}
