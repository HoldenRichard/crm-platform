import Link from 'next/link'
import { serverApi } from '@/lib/serverApi'
import type { Business } from '@/lib/types'
import { Building2, LayoutDashboard, AlertTriangle, Plus, Settings } from 'lucide-react'

export const dynamic = 'force-dynamic'

export default async function BusinessesPage() {
  let businesses: Business[] = []
  try {
    businesses = await serverApi.businesses.list()
  } catch {
    // API not running yet — show empty state
  }

  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-[20px] font-semibold text-white">Businesses</h1>
          <p className="text-[13px] text-white/40 mt-0.5">
            {businesses.length} registered
          </p>
        </div>
        <Link
          href="/businesses/new"
          className="bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors flex items-center gap-2 cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" />
          Add Business
        </Link>
      </div>

      {/* Table / List */}
      {businesses.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 text-center">
          <Building2 className="w-8 h-8 text-white/20" />
          <p className="text-[13px] text-white/40 mt-3">No businesses yet</p>
          <p className="text-[13px] text-white/20 mt-1">
            Add your first business to start enforcing leads
          </p>
          <Link
            href="/businesses/new"
            className="mt-4 bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer"
          >
            Add Business
          </Link>
        </div>
      ) : (
        <div className="bg-[#141414] border border-white/[0.06] rounded-lg overflow-hidden">
          {/* Table header */}
          <div className="grid grid-cols-[1fr_160px_160px_120px_100px] border-b border-white/[0.06] px-4 py-2.5">
            <span className="text-[11px] uppercase tracking-wide text-white/30 font-medium">Business</span>
            <span className="text-[11px] uppercase tracking-wide text-white/30 font-medium">SMS Number</span>
            <span className="text-[11px] uppercase tracking-wide text-white/30 font-medium">Owner Phone</span>
            <span className="text-[11px] uppercase tracking-wide text-white/30 font-medium">Timezone</span>
            <span className="text-[11px] uppercase tracking-wide text-white/30 font-medium text-right">Actions</span>
          </div>

          {/* Rows */}
          {businesses.map((biz) => (
            <div
              key={biz.id}
              className="grid grid-cols-[1fr_160px_160px_120px_100px] items-center h-10 px-4 border-b border-white/[0.04] last:border-0 hover:bg-white/[0.03] transition-colors"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <Building2 className="w-3.5 h-3.5 text-white/30 shrink-0" />
                <span className="text-[13px] text-white/80 truncate font-medium">{biz.name}</span>
              </div>
              <span className="text-[13px] text-white/40 font-mono truncate">{biz.sms_number}</span>
              <span className="text-[13px] text-white/40 font-mono truncate">{biz.owner_phone}</span>
              <span className="text-[13px] text-white/40 truncate">{biz.timezone.replace('America/', '')}</span>
              <div className="flex items-center gap-1.5 justify-end">
                <Link
                  href={`/dashboard/${biz.id}`}
                  className="w-7 h-7 rounded-md flex items-center justify-center text-white/40 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer"
                  title="Dashboard"
                >
                  <LayoutDashboard className="w-3.5 h-3.5" />
                </Link>
                <Link
                  href={`/failures/${biz.id}`}
                  className="w-7 h-7 rounded-md flex items-center justify-center text-white/40 hover:text-[#E5484D] hover:bg-white/[0.06] transition-colors cursor-pointer"
                  title="Failures"
                >
                  <AlertTriangle className="w-3.5 h-3.5" />
                </Link>
                <Link
                  href={`/businesses/${biz.id}/edit`}
                  className="w-7 h-7 rounded-md flex items-center justify-center text-white/40 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer"
                  title="Edit"
                >
                  <Settings className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
