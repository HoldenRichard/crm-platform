import { Skeleton } from '@/components/ui/Skeleton'

export default function BusinessesLoading() {
  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div className="space-y-2">
          <Skeleton className="h-5 w-32" />
          <Skeleton className="h-3 w-24" />
        </div>
        <Skeleton className="h-8 w-32 rounded-md" />
      </div>
      <div className="bg-[#141414] border border-white/[0.06] rounded-lg overflow-hidden">
        <div className="grid grid-cols-[1fr_160px_160px_120px_100px] px-4 py-2.5 border-b border-white/[0.06] gap-4">
          {[...Array(5)].map((_, i) => <Skeleton key={i} className="h-3 w-full" />)}
        </div>
        {[...Array(4)].map((_, i) => (
          <div key={i} className="grid grid-cols-[1fr_160px_160px_120px_100px] items-center h-10 px-4 gap-4 border-b border-white/[0.04] last:border-0">
            {[...Array(4)].map((_, j) => <Skeleton key={j} className="h-3.5 w-full" />)}
            <div className="flex gap-1.5 justify-end">
              <Skeleton className="w-7 h-7 rounded-md" />
              <Skeleton className="w-7 h-7 rounded-md" />
              <Skeleton className="w-7 h-7 rounded-md" />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
