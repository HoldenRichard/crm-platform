import { Skeleton, SkeletonMetrics, SkeletonKanban } from '@/components/ui/Skeleton'

export default function DashboardLoading() {
  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div className="space-y-2">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-3 w-28" />
        </div>
        <Skeleton className="h-8 w-32 rounded-md" />
      </div>
      <SkeletonMetrics />
      <div className="mt-6 space-y-4">
        <Skeleton className="h-3 w-28" />
        <SkeletonKanban />
      </div>
    </div>
  )
}
