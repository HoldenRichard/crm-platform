export interface Business {
  id: string
  name: string
  owner_phone: string
  timezone: string
  sms_number: string
  created_at: string
}

export type LeadState = 'NEW' | 'ACKED' | 'FOLLOWUP_PENDING' | 'COMPLETED' | 'DONE'

export interface Lead {
  id: string
  phone: string
  name: string | null
  source: string
  created_at: string
  state: LeadState
  last_touch_at: string | null
  unsubscribed: boolean
  acknowledged_at: string | null
  completed_at: string | null
  paused_until: string | null
}

export interface Metrics {
  total_leads: number
  overdue_tasks: number
  sms_sent_today: number
  by_state: Record<LeadState, number>
}

export interface Task {
  task_id: string
  lead_id: string
  lead_phone: string
  task_type: string
  status: string
  due_at: string | null
  overdue_minutes: number | null
  state: string
  unsubscribed: boolean
  last_touch_at: string | null
}

export interface FailuresResponse {
  business_id: string
  total: number
  limit: number
  offset: number
  items: Task[]
}

export interface SMSMessage {
  id: string
  direction: 'inbound' | 'outbound'
  body: string
  purpose: string
  status: string
  timestamp: string
}

export interface SMSThread {
  lead: {
    id: string
    phone: string
    name: string | null
    source: string
    created_at: string
    state: LeadState
    unsubscribed: boolean
  }
  messages: SMSMessage[]
}

export interface TimelineEntry {
  kind: string
  label: string
  event_type?: string
  timestamp: string | null
}

export interface SMSTemplate {
  purpose: string
  body: string
  updated_at: string
}

export interface LeadTimeline {
  lead: {
    id: string
    phone: string
    name: string | null
    source: string
    notes: string | null
    state: LeadState
    unsubscribed: boolean
    acknowledged_at: string | null
    completed_at: string | null
    paused_until: string | null
  }
  timeline: TimelineEntry[]
}
