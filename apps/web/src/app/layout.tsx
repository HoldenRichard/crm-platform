import type { Metadata } from 'next'
import './globals.css'
import { Sidebar } from '@/components/nav/Sidebar'

export const metadata: Metadata = {
  title: 'sms-enforcer | CRM',
  description: 'Lead enforcement dashboard for home service businesses',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#0F0F0F] text-white antialiased">
        <Sidebar />
        <main className="ml-[220px] min-h-screen">{children}</main>
      </body>
    </html>
  )
}
