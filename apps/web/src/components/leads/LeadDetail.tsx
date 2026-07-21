'use client'

import { useState, useRef, useEffect, useTransition } from 'react'
import { useRouter } from 'next/navigation'
import type { SMSThread, SMSMessage, LeadTimeline, TimelineEntry, LeadState } from '@/lib/types'
import { api } from '@/lib/api'
import { formatPhone, timeAgo, cn } from '@/lib/utils'
import {
  ChevronLeft, Phone, Clock, Activity, Send, Loader2,
  CheckCheck, ArrowRight, WifiOff, PauseCircle, FileText,
  Save, AlertCircle, ChevronDown, ChevronUp, Briefcase,
} from 'lucide-react'

// ── State config ──────────────────────────────────────────────────────────────

const STATE_CHIP: Record<string, string> = {
  NEW:              'bg-white/[0.08] text-white/60',
  ACKED:            'bg-[#5E6AD2]/15 text-[#5E6AD2]',
  FOLLOWUP_PENDING: 'bg-[#F76B15]/15 text-[#F76B15]',
  COMPLETED:        'bg-[#30A46C]/15 text-[#30A46C]',
  DONE:             'bg-white/[0.05] text-white/30',
}

const STATE_DOT: Record<string, string> = {
  NEW:              'bg-white/40',
  ACKED:            'bg-[#5E6AD2]',
  FOLLOWUP_PENDING: 'bg-[#F76B15]',
  COMPLETED:        'bg-[#30A46C]',
  DONE:             'bg-white/20',
}

const NEXT_ACTION: Partial<Record<LeadState, { label: string; state: LeadState }>> = {
  NEW:              { label: 'Acknowledge', state: 'ACKED' },
  ACKED:            { label: 'Mark Follow-up', state: 'FOLLOWUP_PENDING' },
  FOLLOWUP_PENDING: { label: 'Mark Complete', state: 'COMPLETED' },
  COMPLETED:        { label: 'Archive', state: 'DONE' },
}

const PURPOSE_LABELS: Record<string, string> = {
  ACK: 'Acknowledgement', ACK_SENT: 'Acknowledgement',
  FOLLOWUP_1: 'Follow-up 1', FOLLOWUP_2: 'Follow-up 2', FOLLOWUP_3: 'Follow-up 3',
  REVIEW: 'Review Request', ALERT: 'Alert', MANUAL: 'Manual', REPLY: 'Reply',
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  })
}

// ── Props ─────────────────────────────────────────────────────────────────────

interface Props {
  leadId: string
  initialThread: SMSThread
}

// ── Component ─────────────────────────────────────────────────────────────────

export function LeadDetail({ leadId, initialThread }: Props) {
  const router = useRouter()
  const [, startTransition] = useTransition()

  const lead = initialThread.lead
  const [messages, setMessages] = useState<SMSMessage[]>(initialThread.messages)
  const [currentState, setCurrentState] = useState<LeadState>(initialThread.lead.state)
  const [unsubscribed] = useState(initialThread.lead.unsubscribed)

  const [stateLoading, setStateLoading] = useState(false)
  const [completing, setCompleting] = useState(false)
  const [completed, setCompleted] = useState(false)

  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  const [note, setNote] = useState('')
  const [noteSaving, setNoteSaving] = useState(false)
  const [noteSaved, setNoteSaved] = useState(false)

  const [timeline, setTimeline] = useState<LeadTimeline | null>(null)
  const [timelineOpen, setTimelineOpen] = useState(false)
  const [paused, setPaused] = useState<string | null>(null)

  useEffect(() => {
    api.leads.timeline(leadId).then((data) => {
      setTimeline(data)
      setNote(data.lead.notes ?? '')
      setPaused(data.lead.paused_until)
    }).catch(() => {})
  }, [leadId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  async function handleComplete() {
    setCompleting(true)
    try {
      await api.leads.complete(leadId)
      setCompleted(true)
      setCurrentState('COMPLETED')
      startTransition(() => router.refresh())
    } catch {
      // silent fail
    } finally {
      setCompleting(false)
    }
  }

  async function handleStateChange(targetState: LeadState) {
    setStateLoading(true)
    try {
      await api.leads.setState(leadId, targetState)
      setCurrentState(targetState)
      startTransition(() => router.refresh())
    } catch {
      // stay on current state
    } finally {
      setStateLoading(false)
    }
  }

  async function handleSend(e: React.FormEvent) {
    e.preventDefault()
    const body = draft.trim()
    if (!body || sending) return

    setSending(true)
    setSendError(null)

    const optimistic: SMSMessage = {
      id: `opt:${Date.now()}`,
      direction: 'outbound',
      body,
      purpose: 'MANUAL',
      status: 'SENDING',
      timestamp: new Date().toISOString(),
    }
    setMessages(prev => [...prev, optimistic])
    setDraft('')

    try {
      const saved = await api.leads.sendSMS(leadId, body)
      setMessages(prev => prev.map(m => m.id === optimistic.id ? saved : m))
    } catch (err) {
      setSendError(err instanceof Error ? err.message : 'Failed to send')
      setMessages(prev => prev.map(m =>
        m.id === optimistic.id ? { ...m, status: 'FAILED' } : m
      ))
    } finally {
      setSending(false)
    }
  }

  async function handleNoteSave() {
    setNoteSaving(true)
    try {
      await api.leads.saveNote(leadId, note)
      setNoteSaved(true)
      setTimeout(() => setNoteSaved(false), 2000)
    } catch {
      // silent fail
    } finally {
      setNoteSaving(false)
    }
  }

  const nextAction = NEXT_ACTION[currentState]
  const isPaused = paused && new Date(paused) > new Date()
  const chipStyle = STATE_CHIP[currentState] ?? STATE_CHIP.NEW
  const dotStyle = STATE_DOT[currentState] ?? STATE_DOT.NEW

  return (
    <div className="px-8 py-6 max-w-[1100px] mx-auto">

      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <button
            onClick={() => router.back()}
            className="w-7 h-7 rounded-md flex items-center justify-center text-white/40 hover:text-white hover:bg-white/[0.06] transition-colors cursor-pointer shrink-0"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <div>
            <h1 className="text-[20px] font-semibold text-white font-mono">{formatPhone(lead.phone)}</h1>
            {lead.name && <p className="text-[13px] text-white/40 mt-0.5">{lead.name}</p>}
          </div>
        </div>
        <span className={cn(
          'rounded-full px-2 py-0.5 text-[11px] font-medium flex items-center gap-1.5 shrink-0',
          chipStyle
        )}>
          <span className={cn('w-1.5 h-1.5 rounded-full shrink-0', dotStyle)} />
          {currentState.replace(/_/g, ' ')}
        </span>
      </div>

      {/* Banners */}
      {unsubscribed && (
        <div className="flex items-center gap-2 px-4 py-3 rounded-lg bg-[#E5484D]/10 border border-[#E5484D]/20 text-[13px] text-[#E5484D] mb-4">
          <WifiOff className="w-4 h-4 shrink-0" />
          This lead has unsubscribed — do not send SMS
        </div>
      )}
      {isPaused && (
        <div className="flex items-center gap-2 px-4 py-3 rounded-lg bg-[#F76B15]/10 border border-[#F76B15]/20 text-[13px] text-[#F76B15] mb-4">
          <PauseCircle className="w-4 h-4 shrink-0" />
          Paused until {formatTime(paused!)} — lead recently replied
        </div>
      )}

      {/* Two-column layout: thread left (60%), info right (40%) */}
      <div className="grid grid-cols-1 lg:grid-cols-[3fr_2fr] gap-6">

        {/* ── Left: SMS Thread ──────────────────────────────────────────── */}
        <div className="flex flex-col gap-3">
          <h2 className="text-[11px] uppercase tracking-wide text-white/30 font-medium">
            SMS Conversation · {messages.length} messages
          </h2>

          {/* Thread */}
          <div className="bg-[#141414] border border-white/[0.06] rounded-lg p-4 flex flex-col gap-3 max-h-[480px] overflow-y-auto">
            {messages.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-8 text-center">
                <p className="text-[13px] text-white/40">No messages yet</p>
              </div>
            ) : (
              messages.map((msg) => {
                const isOut = msg.direction === 'outbound'
                return (
                  <div key={msg.id} className={cn('flex flex-col gap-1', isOut ? 'items-end' : 'items-start')}>
                    <span className="text-[11px] text-white/30 px-1">
                      {PURPOSE_LABELS[msg.purpose] ?? msg.purpose} · {formatTime(msg.timestamp)}
                    </span>
                    <div className={cn(
                      'max-w-[80%] text-[13px] px-3 py-2 leading-relaxed',
                      isOut
                        ? 'bg-[#5E6AD2]/20 border border-[#5E6AD2]/30 rounded-xl rounded-tr-sm text-white'
                        : 'bg-white/[0.06] rounded-xl rounded-tl-sm border border-white/[0.06] text-white/80'
                    )}>
                      {msg.body || <span className="italic text-white/30">(empty)</span>}
                    </div>
                    {isOut && (
                      <span className={cn('text-[11px] px-1',
                        msg.status === 'SENT'    ? 'text-[#30A46C]' :
                        msg.status === 'FAILED'  ? 'text-[#E5484D]' :
                        msg.status === 'SENDING' ? 'text-white/30' : 'text-white/20'
                      )}>
                        {msg.status}
                      </span>
                    )}
                  </div>
                )
              })
            )}
            <div ref={bottomRef} />
          </div>

          {/* Compose */}
          {unsubscribed ? (
            <div className="bg-[#141414] border border-[#E5484D]/10 rounded-lg px-4 py-3 text-[13px] text-white/30 text-center">
              SMS disabled — lead has unsubscribed
            </div>
          ) : (
            <form onSubmit={handleSend} className="bg-[#141414] border border-white/[0.06] rounded-lg p-3 flex items-end gap-3">
              <textarea
                value={draft}
                onChange={e => setDraft(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    handleSend(e as unknown as React.FormEvent)
                  }
                }}
                placeholder="Type a message… (Enter to send, Shift+Enter for newline)"
                rows={2}
                className="flex-1 bg-transparent resize-none text-[13px] text-white placeholder:text-white/30 focus:outline-none leading-relaxed"
              />
              <button
                type="submit"
                disabled={!draft.trim() || sending}
                className="w-7 h-7 rounded-md flex items-center justify-center bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white transition-colors disabled:opacity-40 cursor-pointer shrink-0"
              >
                {sending
                  ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  : <Send className="w-3.5 h-3.5" />
                }
              </button>
            </form>
          )}

          {sendError && (
            <p className="text-[13px] text-[#E5484D] px-1">{sendError}</p>
          )}
        </div>

        {/* ── Right: Info, Actions, Notes, Timeline ──────────────────────── */}
        <div className="space-y-4">

          {/* Lead Info */}
          <div className="bg-[#141414] border border-white/[0.06] rounded-lg p-4 space-y-4">
            <h2 className="text-[11px] uppercase tracking-wide text-white/30 font-medium">Lead Info</h2>

            <div className="space-y-2.5">
              <div className="flex items-center gap-2">
                <Phone className="w-3.5 h-3.5 text-white/30 shrink-0" />
                <span className="text-[13px] font-mono text-white/70">{formatPhone(lead.phone)}</span>
              </div>
              <div className="flex items-center gap-2">
                <Activity className="w-3.5 h-3.5 text-white/30 shrink-0" />
                <span className="text-[13px] text-white/50 capitalize">{lead.source.replace(/_/g, ' ')}</span>
              </div>
              <div className="flex items-center gap-2">
                <Clock className="w-3.5 h-3.5 text-white/30 shrink-0" />
                <span className="text-[13px] text-white/50">
                  {timeAgo(initialThread.lead.created_at ?? new Date().toISOString())}
                </span>
              </div>
            </div>

            {/* Actions */}
            <div className="pt-3 border-t border-white/[0.06] space-y-2">
              <p className="text-[11px] uppercase tracking-wide text-white/30 font-medium">Actions</p>
              {nextAction && currentState !== 'DONE' && !unsubscribed && (
                <button
                  onClick={() => handleStateChange(nextAction.state)}
                  disabled={stateLoading}
                  className="w-full flex items-center justify-center gap-2 bg-[#5E6AD2] hover:bg-[#6E7AE2] text-white rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer disabled:opacity-50"
                >
                  {stateLoading
                    ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    : <ArrowRight className="w-3.5 h-3.5" />
                  }
                  {nextAction.label}
                </button>
              )}
              {!unsubscribed && currentState !== 'DONE' && !completed && (
                <button
                  onClick={handleComplete}
                  disabled={completing || completed}
                  className="w-full flex items-center justify-center gap-2 bg-[#30A46C]/10 hover:bg-[#30A46C]/20 border border-[#30A46C]/20 text-[#30A46C] rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer disabled:opacity-50"
                >
                  {completing
                    ? <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    : <Briefcase className="w-3.5 h-3.5" />
                  }
                  Mark Job Complete
                </button>
              )}
              {completed && (
                <div className="flex items-center gap-2 text-[13px] text-[#30A46C] py-1">
                  <CheckCheck className="w-3.5 h-3.5" />
                  Job marked complete
                </div>
              )}
              {currentState === 'DONE' && (
                <div className="flex items-center gap-2 text-[13px] text-white/30 py-1">
                  <CheckCheck className="w-3.5 h-3.5" />
                  Lead archived
                </div>
              )}
              {unsubscribed && (
                <div className="flex items-center gap-2 text-[13px] text-[#E5484D] py-1">
                  <AlertCircle className="w-3.5 h-3.5" />
                  Actions disabled
                </div>
              )}
            </div>
          </div>

          {/* Notes */}
          <div className="bg-[#141414] border border-white/[0.06] rounded-lg p-4 space-y-3">
            <div className="flex items-center gap-2">
              <FileText className="w-3.5 h-3.5 text-white/30" />
              <h2 className="text-[11px] uppercase tracking-wide text-white/30 font-medium">Notes</h2>
            </div>
            <textarea
              value={note}
              onChange={e => setNote(e.target.value)}
              placeholder="Add private notes about this lead…"
              rows={4}
              className="bg-white/[0.04] border border-white/[0.08] focus:border-[#5E6AD2]/60 focus:outline-none rounded-md px-3 py-1.5 text-[13px] text-white placeholder:text-white/30 w-full resize-none leading-relaxed"
            />
            <button
              onClick={handleNoteSave}
              disabled={noteSaving}
              className="flex items-center gap-1.5 bg-white/[0.06] hover:bg-white/[0.09] border border-white/[0.08] text-white/80 rounded-md px-3 py-1.5 text-[13px] font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              {noteSaving
                ? <Loader2 className="w-3 h-3 animate-spin" />
                : noteSaved
                ? <CheckCheck className="w-3 h-3 text-[#30A46C]" />
                : <Save className="w-3 h-3" />
              }
              {noteSaved ? 'Saved' : 'Save note'}
            </button>
          </div>

          {/* Timeline (collapsible) */}
          {timeline && timeline.timeline.length > 0 && (
            <div className="bg-[#141414] border border-white/[0.06] rounded-lg overflow-hidden">
              <button
                onClick={() => setTimelineOpen(v => !v)}
                className="w-full flex items-center justify-between px-4 py-3 text-[11px] uppercase tracking-wide text-white/30 font-medium hover:bg-white/[0.03] transition-colors cursor-pointer"
              >
                <span>Activity · {timeline.timeline.length}</span>
                {timelineOpen
                  ? <ChevronUp className="w-3.5 h-3.5" />
                  : <ChevronDown className="w-3.5 h-3.5" />
                }
              </button>
              {timelineOpen && (
                <div className="px-4 pb-4 border-t border-white/[0.06] pt-3 max-h-64 overflow-y-auto">
                  <div className="border-l border-white/[0.08] pl-4 space-y-3">
                    {timeline.timeline.map((entry: TimelineEntry, i: number) => (
                      <div key={i} className="relative flex items-start gap-3 text-[13px]">
                        <span className="absolute -left-5 top-1 w-2 h-2 rounded-full bg-white/20" />
                        <div className="flex-1 min-w-0">
                          <p className="text-white/60 leading-relaxed">{entry.label}</p>
                          {entry.timestamp && (
                            <p className="text-[11px] text-white/30 mt-0.5">{formatTime(entry.timestamp)}</p>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
