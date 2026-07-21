'use client'

import { useEffect, useState, useCallback } from 'react'
import { api } from '@/lib/api'
import { FailuresList } from '@/components/failures/FailuresList'
import type { Task } from '@/lib/types'
import { RefreshCw, AlertTriangle } from 'lucide-react'

interface Props {
  params: { businessId: string }
}

export default function FailuresPage({ params }: Props) {
  const { businessId } = params
  const [failures, setFailures] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)

  const load = useCallback(async () => {
    setRefreshing(true)
    try {
      const data = await api.failures.list(businessId)
      setFailures(data.items)
      setError(null)
    } catch (e) {
      setError(String(e))
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [businessId])

  useEffect(() => {
    load()
    const interval = setInterval(load, 30000)
    return () => clearInterval(interval)
  }, [load])

  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-[20px] font-semibold text-white flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-[#E5484D]" />
            Failures
          </h1>
          <p className="text-[13px] text-white/40 mt-0.5">
            {failures.length} overdue · auto-refreshes every 30s
          </p>
        </div>
        <button
          onClick={load}
          disabled={refreshing}
          className="flex items-center gap-1.5 bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {loading ? (
        <div className="flex flex-col items-center justify-center py-20 text-center">
          <p className="text-[13px] text-white/40">Loading…</p>
        </div>
      ) : error ? (
        <div className="bg-[#E5484D]/10 border border-[#E5484D]/20 rounded-lg px-4 py-3">
          <p className="text-[13px] text-[#E5484D]">{error}</p>
        </div>
      ) : (
        <FailuresList failures={failures} onRefresh={load} />
      )}
    </div>
  )
}
