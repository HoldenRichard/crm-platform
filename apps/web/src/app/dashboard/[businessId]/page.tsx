import Link from 'next/link'
import { serverApi } from '@/lib/serverApi'
import { MetricsBar } from '@/components/dashboard/MetricsBar'
import { KanbanBoard } from '@/components/dashboard/KanbanBoard'
import { AlertTriangle } from 'lucide-react'

export const dynamic = 'force-dynamic'

interface Props {
  params: { businessId: string }
}

export default async function DashboardPage({ params }: Props) {
  const { businessId } = params

  const [business, leads, metrics] = await Promise.all([
    serverApi.businesses.get(businessId),
    serverApi.businesses.leads(businessId),
    serverApi.businesses.metrics(businessId),
  ])

  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-[20px] font-semibold text-white">{business.name}</h1>
          <p className="text-[13px] text-white/40 mt-0.5 font-mono">{business.sms_number}</p>
        </div>
        <Link
          href={`/failures/${businessId}`}
          className={
            metrics.overdue_tasks > 0
              ? 'flex items-center gap-2 bg-[#E5484D]/10 hover:bg-[#E5484D]/20 border border-[#E5484D]/20 text-[#E5484D] rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer'
              : 'flex items-center gap-2 bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer'
          }
        >
          <AlertTriangle className="w-3.5 h-3.5" />
          {metrics.overdue_tasks > 0 ? (
            <span>{metrics.overdue_tasks} overdue</span>
          ) : (
            <span>Failures</span>
          )}
        </Link>
      </div>

      {/* Metrics */}
      <MetricsBar metrics={metrics} />

      {/* Pipeline */}
      <div className="mt-6">
        <h2 className="text-[11px] uppercase tracking-wide text-white/30 font-medium mb-4">
          Lead Pipeline
        </h2>
        <KanbanBoard leads={leads} />
      </div>
    </div>
  )
}
