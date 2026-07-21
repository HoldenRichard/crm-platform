import type { SMSThread as SMSThreadType } from '@/lib/types'
import { cn } from '@/lib/utils'

interface Props {
  thread: SMSThreadType
}

const PURPOSE_LABELS: Record<string, string> = {
  ACK:        'Acknowledgement',
  FOLLOWUP_1: 'Follow-up 1',
  FOLLOWUP_2: 'Follow-up 2',
  FOLLOWUP_3: 'Follow-up 3',
  REVIEW:     'Review Request',
  ALERT:      'Alert',
  REPLY:      'Reply',
  MANUAL:     'Manual',
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  })
}

export function SMSThread({ thread }: Props) {
  if (thread.messages.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-12 text-center">
        <p className="text-[13px] text-white/40">No messages yet</p>
      </div>
    )
  }

  return (
    <div className="bg-[#141414] border border-white/[0.06] rounded-lg p-4 space-y-4 max-h-[600px] overflow-y-auto">
      {thread.messages.map((msg) => {
        const isOut = msg.direction === 'outbound'
        return (
          <div key={msg.id} className={cn('flex flex-col gap-1', isOut ? 'items-end' : 'items-start')}>
            <span className="text-[11px] text-white/30 px-1">
              {PURPOSE_LABELS[msg.purpose] ?? msg.purpose} · {formatTime(msg.timestamp)}
            </span>
            <div className={cn(
              'max-w-[80%] rounded-xl text-[13px] px-3 py-2 leading-relaxed',
              isOut
                ? 'bg-[#5E6AD2]/20 border border-[#5E6AD2]/30 text-white rounded-tr-sm'
                : 'bg-white/[0.06] border border-white/[0.06] text-white/80 rounded-tl-sm'
            )}>
              {msg.body || <span className="italic text-white/30">(empty)</span>}
            </div>
            {isOut && (
              <span className={cn('text-[11px] px-1',
                msg.status === 'SENT'    ? 'text-[#30A46C]' :
                msg.status === 'FAILED'  ? 'text-[#E5484D]' : 'text-white/30'
              )}>
                {msg.status}
              </span>
            )}
          </div>
        )
      })}
    </div>
  )
}
