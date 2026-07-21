'use client'

import { useState, useMemo } from 'react'
import { Search, X } from 'lucide-react'
import type { Lead, LeadState } from '@/lib/types'
import { LeadCard } from './LeadCard'

interface Props {
  leads: Lead[]
}

const COLUMNS: { state: LeadState; label: string }[] = [
  { state: 'NEW',              label: 'New' },
  { state: 'ACKED',            label: 'Acked' },
  { state: 'FOLLOWUP_PENDING', label: 'Follow-up' },
  { state: 'COMPLETED',        label: 'Completed' },
  { state: 'DONE',             label: 'Done' },
]

export function KanbanBoard({ leads }: Props) {
  const [query, setQuery] = useState('')

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return leads
    return leads.filter((l) =>
      l.phone.includes(q) ||
      (l.name?.toLowerCase().includes(q)) ||
      l.source.toLowerCase().includes(q)
    )
  }, [leads, query])

  const byState = useMemo(
    () =>
      COLUMNS.reduce<Record<LeadState, Lead[]>>(
        (acc, col) => {
          acc[col.state] = filtered.filter((l) => l.state === col.state)
          return acc
        },
        {} as Record<LeadState, Lead[]>
      ),
    [filtered]
  )

  const totalShown = filtered.length

  return (
    <div className="space-y-4">
      {/* Search bar */}
      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-white/30 pointer-events-none" />
        <input
          type="text"
          placeholder="Filter by name, phone, or source…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="w-full pl-9 pr-8 bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md py-1.5 text-[13px] text-white placeholder:text-white/30"
        />
        {query && (
          <button
            onClick={() => setQuery('')}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-white/30 hover:text-white transition-colors cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {/* Result count when filtering */}
      {query && (
        <p className="text-[13px] text-white/40">
          {totalShown} lead{totalShown !== 1 ? 's' : ''} match &ldquo;{query}&rdquo;
        </p>
      )}

      {/* Kanban columns */}
      <div className="flex gap-4 overflow-x-auto pb-4">
        {COLUMNS.map(({ state, label }) => {
          const colLeads = byState[state]
          return (
            <div key={state} className="flex-none w-72">
              {/* Column header */}
              <div className="flex items-center gap-2 mb-3 px-1">
                <span className="text-[12px] uppercase tracking-wide text-white/30 font-medium">
                  {label}
                </span>
                <span className="ml-auto text-[11px] text-white/20">
                  {colLeads.length}
                </span>
              </div>

              {/* Column container */}
              <div className="bg-white/[0.03] rounded-xl p-3 space-y-2 min-h-[80px]">
                {colLeads.length === 0 ? (
                  <div className="flex flex-col items-center justify-center py-6 text-center">
                    <span className="text-[11px] text-white/20">
                      {query ? 'No matches' : 'No leads'}
                    </span>
                  </div>
                ) : (
                  colLeads.map((lead) => <LeadCard key={lead.id} lead={lead} />)
                )}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
