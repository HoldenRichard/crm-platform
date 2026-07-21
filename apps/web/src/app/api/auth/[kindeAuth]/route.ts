import { handleAuth } from '@kinde-oss/kinde-auth-nextjs/server'
import { NextRequest } from 'next/server'

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const authHandler = handleAuth as any

export async function GET(
  request: NextRequest,
  { params }: { params: { kindeAuth: string } }
): Promise<Response> {
  return authHandler(request, params.kindeAuth)
}
