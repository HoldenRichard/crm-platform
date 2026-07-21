'use client'

import { useState } from 'react'
import Link from 'next/link'
import type { Task } from '@/lib/types'
import { api } from '@/lib/api'
import { formatPhone } from '@/lib/utils'
import { AlertTriangle, CheckCircle, Clock } from 'lucide-react'

interface Props {
  failures: Task[]
  onRefresh: () => void
}

const TASK_LABELS: Record<string, string> = {
  ACK_DUE: 'Ack Due',
  FOLLOWUP_1_DUE: 'Follow-up 1',
  FOLLOWUP_2_DUE: 'Follow-up 2',
  FOLLOWUP_3_DUE: 'Follow-up 3',
  REVIEW_DUE: 'Review',
  ALERT: 'Alert',
}

// Escalation level using the new design palette
const ESCALATION_LEVEL: Record<string, { level: string; className: string }> = {
  ACK_DUE:        { level: 'L1', className: 'bg-[#F76B15]/10 text-[#F76B15] border border-[#F76B15]/20' },
  FOLLOWUP_1_DUE: { level: 'L2', className: 'bg-[#F76B15]/15 text-[#F76B15] border border-[#F76B15]/25' },
  FOLLOWUP_2_DUE: { level: 'L2', className: 'bg-[#F76B15]/15 text-[#F76B15] border border-[#F76B15]/25' },
  FOLLOWUP_3_DUE: { level: 'L3', className: 'bg-[#E5484D]/10 text-[#E5484D] border border-[#E5484D]/20' },
  REVIEW_DUE:     { level: 'L3', className: 'bg-[#E5484D]/10 text-[#E5484D] border border-[#E5484D]/20' },
  ALERT:          { level: 'L3', className: 'bg-[#E5484D]/10 text-[#E5484D] border border-[#E5484D]/20' },
}

function overdueLabel(minutes: number | null): string {
  if (!minutes) return '—'
  if (minutes < 60) return `${minutes}m overdue`
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h overdue`
  return `${Math.floor(minutes / 1440)}d overdue`
}

function isL3(taskType: string): boolean {
  return ['FOLLOWUP_3_DUE', 'REVIEW_DUE', 'ALERT'].includes(taskType)
}

export function FailuresList({ failures, onRefresh }: Props) {
  const [loading, setLoading] = useState<string | null>(null)

  async function handle(action: 'resolve' | 'snooze', taskId: string) {
    setLoading(taskId + action)
    try {
      if (action === 'resolve') await api.failures.resolve(taskId)
      else await api.failures.snooze(taskId)
      onRefresh()
    } catch (e) {
      alert(`Failed: ${e}`)
    } finally {
      setLoading(null)
    }
  }

  if (failures.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-20 text-center">
        <CheckCircle className="w-8 h-8 text-white/20" />
        <p className="text-[13px] text-white/40 mt-3">All clear</p>
        <p className="text-[13px] text-white/20 mt-1">No overdue obligations</p>
      </div>
    )
  }

  return (
    <div className="bg-[#141414] border border-white/[0.06] rounded-lg overflow-hidden">
      <table className="w-full">
        <thead>
          <tr className="border-b border-white/[0.06]">
            <th className="text-left px-4 py-2.5 text-[11px] uppercase tracking-wide text-white/30 font-medium">Lead</th>
            <th className="text-left px-4 py-2.5 text-[11px] uppercase tracking-wide text-white/30 font-medium">Escalation</th>
            <th className="text-left px-4 py-2.5 text-[11px] uppercase tracking-wide text-white/30 font-medium">Task</th>
            <th className="text-left px-4 py-2.5 text-[11px] uppercase tracking-wide text-white/30 font-medium">Overdue</th>
            <th className="text-left px-4 py-2.5 text-[11px] uppercase tracking-wide text-white/30 font-medium">State</th>
            <th className="px-4 py-2.5" />
          </tr>
        </thead>
        <tbody>
          {failures.map((task) => {
            const escalation = ESCALATION_LEVEL[task.task_type]
            const l3 = isL3(task.task_type)
            return (
              <tr
                key={task.task_id}
                className={`h-10 border-b border-white/[0.04] last:border-0 hover:bg-white/[0.03] transition-colors ${l3 ? 'bg-[#E5484D]/[0.03]' : ''}`}
              >
                <td className="px-4">
                  <Link
                    href={`/leads/${task.lead_id}`}
                    className="text-[13px] font-mono text-[#5E6AD2] hover:text-white cursor-pointer transition-colors"
                  >
                    {formatPhone(task.lead_phone)}
                  </Link>
                </td>
                <td className="px-4">
                  {escalation ? (
                    <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${escalation.className}`}>
                      {escalation.level}
                    </span>
                  ) : (
                    <span className="text-[13px] text-white/20">—</span>
                  )}
                </td>
                <td className="px-4">
                  <span className="text-[13px] text-white/60">
                    {TASK_LABELS[task.task_type] ?? task.task_type}
                  </span>
                </td>
                <td className="px-4">
                  <div className="flex items-center gap-1.5 text-[13px] text-[#E5484D]">
                    <AlertTriangle className="w-3 h-3" />
                    {overdueLabel(task.overdue_minutes)}
                  </div>
                </td>
                <td className="px-4">
                  <span className="text-[13px] text-white/40">{task.state || '—'}</span>
                </td>
                <td className="px-4">
                  <div className="flex items-center gap-1.5 justify-end">
                    <button
                      onClick={() => handle('snooze', task.task_id)}
                      disabled={!!loading || task.unsubscribed}
                      className="flex items-center gap-1 bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-2.5 py-1 text-[13px] font-medium transition-colors disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                    >
                      <Clock className="w-3 h-3" />
                      Snooze 24h
                    </button>
                    <button
                      onClick={() => handle('resolve', task.task_id)}
                      disabled={!!loading || task.unsubscribed}
                      className="flex items-center gap-1 bg-[#30A46C]/10 hover:bg-[#30A46C]/20 border border-[#30A46C]/20 text-[#30A46C] rounded-md px-2.5 py-1 text-[13px] font-medium transition-colors disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
                    >
                      <CheckCircle className="w-3 h-3" />
                      Resolve
                    </button>
                  </div>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
