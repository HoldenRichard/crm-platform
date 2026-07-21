import { withAuth } from '@kinde-oss/kinde-auth-nextjs/middleware'
import type { NextRequest } from 'next/server'

export default function middleware(request: NextRequest) {
  return withAuth(request)
}

export const config = {
  matcher: [
    '/((?!_next/static|_next/image|favicon.ico|api/auth).*)',
  ],
}
