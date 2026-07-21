'use client'

import { useEffect } from 'react'
import Link from 'next/link'
import { AlertTriangle, RefreshCw, ChevronLeft } from 'lucide-react'

export default function FailuresError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  useEffect(() => { console.error(error) }, [error])

  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      <div className="flex flex-col items-center justify-center py-20 text-center space-y-4">
        <div className="w-10 h-10 rounded-lg bg-[#E5484D]/10 border border-[#E5484D]/20 flex items-center justify-center">
          <AlertTriangle className="w-5 h-5 text-[#E5484D]" />
        </div>
        <p className="text-[13px] text-white/40">Failed to load failures — {error.message || 'API may be down'}</p>
        <div className="flex gap-2 justify-center">
          <Link
            href="/businesses"
            className="flex items-center gap-1.5 bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer"
          >
            <ChevronLeft className="w-3.5 h-3.5" /> Businesses
          </Link>
          <button
            onClick={reset}
            className="flex items-center gap-1.5 bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Retry
          </button>
        </div>
      </div>
    </div>
  )
}
