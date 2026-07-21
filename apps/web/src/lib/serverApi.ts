import { getKindeServerSession } from '@kinde-oss/kinde-auth-nextjs/server'
import type { Business, Lead, Metrics, FailuresResponse, SMSThread, LeadTimeline } from './types'

const BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

async function authHeaders(): Promise<Record<string, string>> {
  try {
    const { getAccessToken } = getKindeServerSession()
    const tokenObj = await getAccessToken()
    const token = typeof tokenObj === 'string' ? tokenObj : (tokenObj as { token?: string } | null)?.token
    if (token) return { Authorization: `Bearer ${token}` }
  } catch {
    // not in a request context
  }
  return {}
}

async function get<T>(path: string): Promise<T> {
  const headers = await authHeaders()
  const res = await fetch(`${BASE}${path}`, { cache: 'no-store', headers })
  if (!res.ok) throw new Error(`GET ${path} → ${res.status}`)
  return res.json()
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const headers = await authHeaders()
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw new Error(`POST ${path} → ${res.status}`)
  return res.json()
}

export const serverApi = {
  businesses: {
    list: () => get<Business[]>('/crm/businesses'),
    get: (id: string) => get<Business>(`/crm/businesses/${id}`),
    leads: (id: string, state?: string) =>
      get<Lead[]>(`/crm/businesses/${id}/leads${state ? `?state=${state}` : ''}`),
    metrics: (id: string) => get<Metrics>(`/crm/businesses/${id}/metrics`),
  },
  leads: {
    smsThread: (id: string) => get<SMSThread>(`/crm/leads/${id}/sms-thread`),
    timeline: (id: string) => get<LeadTimeline>(`/crm/leads/${id}/timeline`),
  },
  failures: {
    list: (businessId: string) => get<FailuresResponse>(`/admin/failures/${businessId}`),
  },
}
