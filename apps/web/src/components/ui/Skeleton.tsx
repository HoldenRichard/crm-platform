import { cn } from '@/lib/utils'

export function Skeleton({ className }: { className?: string }) {
  return (
    <div className={cn('animate-pulse rounded-md bg-white/[0.06]', className)} />
  )
}

export function SkeletonCard({ className }: { className?: string }) {
  return (
    <div className={cn('bg-[#1A1A1A] border border-white/[0.06] rounded-lg p-3 space-y-3', className)}>
      <div className="flex items-center justify-between">
        <Skeleton className="h-4 w-28" />
        <Skeleton className="h-3 w-3 rounded-full" />
      </div>
      <Skeleton className="h-3 w-20" />
      <div className="flex items-center justify-between">
        <Skeleton className="h-5 w-16 rounded-full" />
        <Skeleton className="h-3 w-12" />
      </div>
    </div>
  )
}

export function SkeletonMetrics() {
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
      {[...Array(4)].map((_, i) => (
        <div key={i} className="bg-[#141414] border border-white/[0.06] rounded-lg p-4 space-y-3">
          <div className="flex items-center justify-between">
            <Skeleton className="h-3 w-20" />
            <Skeleton className="h-4 w-4" />
          </div>
          <Skeleton className="h-9 w-16" />
        </div>
      ))}
    </div>
  )
}

export function SkeletonKanban() {
  return (
    <div className="flex gap-4 overflow-x-auto pb-4">
      {[...Array(5)].map((_, col) => (
        <div key={col} className="flex-none w-72 space-y-3">
          <div className="flex items-center gap-2 px-1 mb-3">
            <Skeleton className="w-2 h-2 rounded-full" />
            <Skeleton className="h-3 w-20" />
          </div>
          {[...Array(col < 3 ? 2 : 1)].map((_, i) => (
            <SkeletonCard key={i} />
          ))}
        </div>
      ))}
    </div>
  )
}

export function SkeletonThread() {
  return (
    <div className="bg-[#141414] border border-white/[0.06] rounded-lg p-4 space-y-4 max-h-[480px] overflow-hidden">
      {[false, true, false, true, true].map((isOut, i) => (
        <div key={i} className={`flex flex-col gap-1 ${isOut ? 'items-end' : 'items-start'}`}>
          <Skeleton className="h-2.5 w-24" />
          <Skeleton className={`h-10 ${isOut ? 'w-3/5' : 'w-2/3'} rounded-xl`} />
        </div>
      ))}
    </div>
  )
}
