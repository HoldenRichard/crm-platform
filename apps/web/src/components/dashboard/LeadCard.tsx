'use client'

import { useState, useTransition } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import type { Lead, LeadState } from '@/lib/types'
import { timeAgo, formatPhone } from '@/lib/utils'
import { WifiOff, CheckCheck, Loader2 } from 'lucide-react'

const STATE_DOT: Record<string, string> = {
  NEW:              'bg-white/40',
  ACKED:            'bg-[#5E6AD2]',
  FOLLOWUP_PENDING: 'bg-[#F76B15]',
  COMPLETED:        'bg-[#30A46C]',
  DONE:             'bg-white/20',
}

const STATE_LABEL: Record<string, string> = {
  NEW:              'New',
  ACKED:            'Acked',
  FOLLOWUP_PENDING: 'Follow-up',
  COMPLETED:        'Completed',
  DONE:             'Done',
}

const SOURCE_LABELS: Record<string, string> = {
  missed_call:  'Missed Call',
  answered_call:'Call',
  inbound_sms:  'SMS',
  web_form:     'Web Form',
  sms_reply:    'SMS Reply',
}

const NEXT_ACTION: Partial<Record<LeadState, { label: string; state: string }>> = {
  NEW:              { label: 'ACK', state: 'ACKED' },
  ACKED:            { label: 'Follow-up', state: 'FOLLOWUP_PENDING' },
  FOLLOWUP_PENDING: { label: 'Complete', state: 'COMPLETED' },
  COMPLETED:        { label: 'Done', state: 'DONE' },
}

interface Props {
  lead: Lead
}

export function LeadCard({ lead }: Props) {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  const [optimisticState, setOptimisticState] = useState<LeadState | null>(null)

  const currentState = optimisticState ?? lead.state
  const nextAction = NEXT_ACTION[currentState]
  const dot = STATE_DOT[currentState] ?? 'bg-white/20'

  async function handleAction(e: React.MouseEvent) {
    e.preventDefault()
    if (!nextAction || pending) return
    const targetState = nextAction.state as LeadState
    setOptimisticState(targetState)
    try {
      await fetch(`/api/proxy/crm/leads/${lead.id}/state`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ state: targetState }),
      })
      startTransition(() => router.refresh())
    } catch {
      setOptimisticState(null)
    }
  }

  return (
    <Link href={`/leads/${lead.id}`} className="cursor-pointer block group">
      <div className="bg-[#1A1A1A] border border-white/[0.06] rounded-lg p-3 space-y-2.5 group-hover:border-white/[0.12] transition-colors">
        {/* Phone + unsub */}
        <div className="flex items-start justify-between gap-2">
          <span className="text-[13px] font-mono text-white/80 leading-none">
            {formatPhone(lead.phone)}
          </span>
          {lead.unsubscribed && (
            <span title="Unsubscribed" className="shrink-0 mt-0.5">
              <WifiOff className="w-3 h-3 text-[#E5484D]" />
            </span>
          )}
        </div>

        {/* Name */}
        {lead.name && (
          <p className="text-[11px] text-white/40 truncate">{lead.name}</p>
        )}

        {/* Source + time + status chip */}
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] text-white/30">
            {SOURCE_LABELS[lead.source] ?? lead.source}
          </span>
          <span className="text-[11px] text-white/30">
            {timeAgo(lead.last_touch_at ?? lead.created_at)}
          </span>
        </div>

        {/* Status chip */}
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium bg-white/[0.05] text-white/50">
            <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dot}`} />
            {STATE_LABEL[currentState] ?? currentState}
          </span>

          {nextAction && !lead.unsubscribed && (
            <button
              onClick={handleAction}
              disabled={pending}
              className="flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium bg-white/[0.04] hover:bg-[#5E6AD2]/15 border border-white/[0.06] hover:border-[#5E6AD2]/30 text-white/40 hover:text-[#5E6AD2] transition-colors disabled:opacity-50 cursor-pointer"
            >
              {pending
                ? <Loader2 className="w-2.5 h-2.5 animate-spin" />
                : <CheckCheck className="w-2.5 h-2.5" />
              }
              {nextAction.label}
            </button>
          )}
        </div>
      </div>
    </Link>
  )
}
