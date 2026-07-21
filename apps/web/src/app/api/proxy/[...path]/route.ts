import { getKindeServerSession } from '@kinde-oss/kinde-auth-nextjs/server'
import { NextRequest, NextResponse } from 'next/server'

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

async function proxyRequest(req: NextRequest, params: { path: string[] }) {
  const { getAccessToken } = getKindeServerSession()
  const tokenObj = await getAccessToken()
  const token = typeof tokenObj === 'string' ? tokenObj : (tokenObj as { token?: string } | null)?.token

  const path = params.path.join('/')
  const search = req.nextUrl.search
  const targetUrl = `${API_BASE}/${path}${search}`

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  }
  if (token) headers['Authorization'] = `Bearer ${token}`

  let body: string | undefined
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    body = await req.text()
  }

  const apiRes = await fetch(targetUrl, {
    method: req.method,
    headers,
    body,
  })

  const data = await apiRes.text()
  return new NextResponse(data, {
    status: apiRes.status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export const GET = (req: NextRequest, { params }: { params: { path: string[] } }) =>
  proxyRequest(req, params)
export const POST = (req: NextRequest, { params }: { params: { path: string[] } }) =>
  proxyRequest(req, params)
export const PATCH = (req: NextRequest, { params }: { params: { path: string[] } }) =>
  proxyRequest(req, params)
export const DELETE = (req: NextRequest, { params }: { params: { path: string[] } }) =>
  proxyRequest(req, params)
