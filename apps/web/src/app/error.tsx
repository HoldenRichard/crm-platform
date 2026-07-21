'use client'

import { useEffect } from 'react'
import { AlertTriangle, RefreshCw } from 'lucide-react'

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  useEffect(() => {
    console.error(error)
  }, [error])

  return (
    <div className="min-h-screen flex items-center justify-center px-6">
      <div className="bg-[#141414] border border-white/[0.06] rounded-xl p-10 text-center max-w-md space-y-4">
        <div className="w-10 h-10 rounded-lg bg-[#E5484D]/10 border border-[#E5484D]/20 flex items-center justify-center mx-auto">
          <AlertTriangle className="w-5 h-5 text-[#E5484D]" />
        </div>
        <div>
          <h2 className="text-[15px] font-semibold text-white">Something went wrong</h2>
          <p className="text-[13px] text-white/40 mt-1">
            {error.message || 'An unexpected error occurred'}
          </p>
        </div>
        <button
          onClick={reset}
          className="flex items-center gap-2 mx-auto bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Try again
        </button>
      </div>
    </div>
  )
}
