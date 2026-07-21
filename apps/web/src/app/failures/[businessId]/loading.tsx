import { Skeleton } from '@/components/ui/Skeleton'

export default function FailuresLoading() {
  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div className="space-y-2">
          <Skeleton className="h-5 w-36" />
          <Skeleton className="h-3 w-24" />
        </div>
        <Skeleton className="h-8 w-24 rounded-md" />
      </div>
      <div className="bg-[#141414] border border-white/[0.06] rounded-lg overflow-hidden">
        <div className="grid grid-cols-6 gap-4 px-4 py-2.5 border-b border-white/[0.06]">
          {[...Array(6)].map((_, i) => <Skeleton key={i} className="h-3 w-full" />)}
        </div>
        {[...Array(5)].map((_, i) => (
          <div key={i} className="grid grid-cols-6 gap-4 items-center px-4 h-10 border-b border-white/[0.04] last:border-0">
            {[...Array(4)].map((_, j) => <Skeleton key={j} className="h-3.5 w-full" />)}
            <Skeleton className="h-5 w-14 rounded-full" />
            <div className="flex gap-2">
              <Skeleton className="h-7 flex-1 rounded-md" />
              <Skeleton className="h-7 flex-1 rounded-md" />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
