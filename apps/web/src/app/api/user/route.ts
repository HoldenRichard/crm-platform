import { getKindeServerSession } from '@kinde-oss/kinde-auth-nextjs/server'
import { NextResponse } from 'next/server'

export async function GET() {
  const { getUser } = getKindeServerSession()
  const user = await getUser()
  return NextResponse.json({
    id: user?.id,
    email: user?.email,
    name: `${user?.given_name ?? ''} ${user?.family_name ?? ''}`.trim(),
  })
}
