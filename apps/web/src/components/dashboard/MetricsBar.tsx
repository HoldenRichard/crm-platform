import type { Metrics } from '@/lib/types'
import { Users, AlertTriangle, MessageSquare, TrendingUp } from 'lucide-react'

interface Props {
  metrics: Metrics
}

const stats = (m: Metrics) => [
  {
    label: 'Total Leads',
    value: m.total_leads,
    icon: Users,
    color: 'text-white/70',
    accent: '',
  },
  {
    label: 'Active',
    value: m.by_state.NEW + m.by_state.ACKED + m.by_state.FOLLOWUP_PENDING,
    icon: TrendingUp,
    color: 'text-[#5E6AD2]',
    accent: '',
  },
  {
    label: 'Overdue Tasks',
    value: m.overdue_tasks,
    icon: AlertTriangle,
    color: m.overdue_tasks > 0 ? 'text-[#E5484D]' : 'text-white/40',
    accent: m.overdue_tasks > 0 ? 'border-[#E5484D]/20' : '',
  },
  {
    label: 'SMS Today',
    value: m.sms_sent_today,
    icon: MessageSquare,
    color: 'text-white/50',
    accent: '',
  },
]

export function MetricsBar({ metrics }: Props) {
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      {stats(metrics).map(({ label, value, icon: Icon, color, accent }) => (
        <div
          key={label}
          className={`bg-[#141414] border border-white/[0.06] rounded-lg p-4 ${accent}`}
        >
          <div className="flex items-center justify-between mb-3">
            <span className="text-[11px] uppercase tracking-wide text-white/30 font-medium">{label}</span>
            <Icon className={`w-3.5 h-3.5 ${color}`} />
          </div>
          <p className={`text-[28px] font-semibold leading-none ${color}`}>{value}</p>
        </div>
      ))}
    </div>
  )
}
