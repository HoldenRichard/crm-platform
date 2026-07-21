import type { Business, Lead, Metrics, FailuresResponse, SMSThread, SMSMessage, LeadTimeline, SMSTemplate } from './types'

// Client components go through /api/proxy which injects the Kinde token server-side
const BASE = '/api/proxy'

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { cache: 'no-store' })
  if (!res.ok) throw new Error(`GET ${path} → ${res.status}`)
  return res.json()
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw new Error(`POST ${path} → ${res.status}`)
  return res.json()
}

async function patch<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`PATCH ${path} → ${res.status}`)
  return res.json()
}

async function put<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`PUT ${path} → ${res.status}`)
  return res.json()
}

export const api = {
  businesses: {
    list: () => get<Business[]>('/crm/businesses'),
    get: (id: string) => get<Business>(`/crm/businesses/${id}`),
    create: (data: Omit<Business, 'created_at'>) =>
      post<{ id: string; name: string }>('/crm/businesses', data),
    update: (id: string, data: Partial<Pick<Business, 'name' | 'owner_phone' | 'timezone'>>) =>
      patch<Business>(`/crm/businesses/${id}`, data),
    leads: (id: string, state?: string) =>
      get<Lead[]>(`/crm/businesses/${id}/leads${state ? `?state=${state}` : ''}`),
    metrics: (id: string) => get<Metrics>(`/crm/businesses/${id}/metrics`),
    templates: (id: string) => get<SMSTemplate[]>(`/crm/businesses/${id}/templates`),
    upsertTemplate: (id: string, purpose: string, body: string) =>
      put<SMSTemplate>(`/crm/businesses/${id}/templates/${purpose}`, { body }),
  },
  leads: {
    smsThread: (id: string) => get<SMSThread>(`/crm/leads/${id}/sms-thread`),
    timeline: (id: string) => get<LeadTimeline>(`/crm/leads/${id}/timeline`),
    setState: (id: string, state: string) =>
      post<{ lead_id: string; state: string }>(`/crm/leads/${id}/state`, { state }),
    sendSMS: (id: string, body: string) =>
      post<SMSMessage>(`/crm/leads/${id}/sms`, { body }),
    saveNote: (id: string, note: string) =>
      patch<{ lead_id: string; note: string }>(`/crm/leads/${id}/note`, { note }),
    complete: (id: string) => post(`/admin/leads/${id}/complete`),
  },
  failures: {
    list: (businessId: string) =>
      get<FailuresResponse>(`/admin/failures/${businessId}`),
    resolve: (taskId: string) => post(`/admin/tasks/${taskId}/resolve`),
    snooze: (taskId: string) => post(`/admin/tasks/${taskId}/snooze`),
  },
}
