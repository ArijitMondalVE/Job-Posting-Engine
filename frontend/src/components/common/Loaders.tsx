import { useIsFetching, useIsMutating } from '@tanstack/react-query'

import { cn } from '@/utils/cn'

interface SpinnerProps {
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

const spinnerSizes = {
  sm: 'h-4 w-4 border-2',
  md: 'h-6 w-6 border-2',
  lg: 'h-10 w-10 border-[3px]',
}

export function Spinner({ size = 'md', className }: SpinnerProps) {
  return (
    <span
      role="status"
      aria-label="Loading"
      className={cn(
        'inline-block animate-spin rounded-full border-primary/25 border-t-primary',
        spinnerSizes[size],
        className,
      )}
    />
  )
}

interface PageLoaderProps {
  label?: string
  sublabel?: string
}

export function PageLoader({
  label = 'Loading workspace...',
  sublabel = 'Syncing records and permissions',
}: PageLoaderProps) {
  return (
    <div className="flex min-h-[320px] w-full flex-col items-center justify-center gap-4 p-8 text-center">
      <div className="relative flex h-16 w-16 items-center justify-center">
        <span className="absolute inset-0 animate-ping rounded-full bg-primary/15" />
        <span className="relative flex h-12 w-12 items-center justify-center rounded-2xl border border-primary/20 bg-card shadow-sm">
          <Spinner size="md" />
        </span>
      </div>
      <div className="space-y-1">
        <p className="text-sm font-semibold text-foreground">{label}</p>
        <p className="text-xs text-muted-foreground">{sublabel}</p>
      </div>
    </div>
  )
}

export function TopProgressBar() {
  const isFetching = useIsFetching()
  const isMutating = useIsMutating()
  const active = isFetching + isMutating > 0

  if (!active) return null

  return (
    <div
      aria-hidden="true"
      className="fixed inset-x-0 top-0 z-50 h-0.5 overflow-hidden bg-primary/15"
    >
      <div className="animate-progress-indeterminate h-full w-full bg-gradient-to-r from-primary/60 via-primary to-indigo-500" />
    </div>
  )
}

export function SkeletonCard() {
  return (
    <div className="rounded-xl border bg-card p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <div className="h-3.5 w-24 animate-pulse rounded bg-muted" />
        <div className="h-7 w-7 animate-pulse rounded-lg bg-muted" />
      </div>
      <div className="mt-4 h-7 w-20 animate-pulse rounded bg-muted" />
      <div className="mt-2 h-3 w-32 animate-pulse rounded bg-muted/70" />
    </div>
  )
}

export function SkeletonTable({ rows = 5 }: { rows?: number }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-card shadow-sm">
      <div className="border-b bg-muted/40 px-4 py-3">
        <div className="h-4 w-48 animate-pulse rounded bg-muted" />
      </div>
      <div className="divide-y">
        {Array.from({ length: rows }).map((_, idx) => (
          <div key={idx} className="flex items-center gap-4 px-4 py-3.5">
            <div className="h-4 w-1/4 animate-pulse rounded bg-muted" />
            <div className="h-4 w-1/3 animate-pulse rounded bg-muted/80" />
            <div className="h-5 w-20 animate-pulse rounded-full bg-muted" />
            <div className="ml-auto h-4 w-16 animate-pulse rounded bg-muted/70" />
          </div>
        ))}
      </div>
    </div>
  )
}
