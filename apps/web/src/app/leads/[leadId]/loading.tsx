import { Skeleton, SkeletonThread } from '@/components/ui/Skeleton'

export default function LeadLoading() {
  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      <div className="flex items-center gap-3 mb-6">
        <div className="space-y-2">
          <Skeleton className="h-5 w-36" />
          <Skeleton className="h-3 w-24" />
        </div>
        <Skeleton className="ml-auto h-6 w-20 rounded-full" />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-[2fr_1fr] gap-6">
        <div className="space-y-3">
          <Skeleton className="h-3 w-40" />
          <SkeletonThread />
          <Skeleton className="h-16 rounded-md" />
        </div>
        <div className="bg-[#141414] border border-white/[0.06] rounded-lg p-4 space-y-4">
          <Skeleton className="h-3 w-20" />
          <div className="space-y-3">
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-4 w-36" />
          </div>
          <div className="pt-3 border-t border-white/[0.06] space-y-2">
            <Skeleton className="h-3 w-16" />
            <Skeleton className="h-8 w-full rounded-md" />
          </div>
        </div>
      </div>
    </div>
  )
}
